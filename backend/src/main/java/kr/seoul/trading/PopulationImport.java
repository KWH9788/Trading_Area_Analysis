package kr.seoul.trading;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.time.format.ResolverStyle;
import java.util.HexFormat;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Imports one verified POI009 observation, preserving observation and collection times. */
@Service
public class PopulationImport {
    private static final DateTimeFormatter SEOUL_TIME = DateTimeFormatter.ofPattern("uuuu-MM-dd HH:mm").withResolverStyle(ResolverStyle.STRICT);
    private final JdbcTemplate jdbc;
    private final JsonMapper mapper;

    public PopulationImport(JdbcTemplate jdbc, JsonMapper mapper) {
        this.jdbc = jdbc;
        this.mapper = mapper;
    }

    @Transactional(rollbackFor = Exception.class)
    public Result importRun(Path dir, UUID id) throws IOException, NoSuchAlgorithmException {
        String run = dir.getFileName().toString();
        if (!run.matches("[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}")) throw new IllegalArgumentException("Invalid source run ID");
        JsonNode manifest = mapper.readTree(Files.readAllBytes(dir.resolve("run.json")));
        String mode = text(manifest, "mode");
        Instant collected;
        String basis;
        if ("authenticated_http".equals(mode)) {
            JsonNode source = manifest.path("sources").path("population");
            if (!"success".equals(text(source, "status")) || !"1/1/POI009".equals(text(source, "query")))
                throw new IllegalArgumentException("Invalid population source record");
            collected = Instant.parse(text(manifest, "started_utc"));
            basis = "run_start_approx";
        } else if ("population_snapshot".equals(mode)) {
            if (!"success".equals(text(manifest, "status")) || !"POI009".equals(text(manifest, "requested_area")))
                throw new IllegalArgumentException("Invalid population source record");
            collected = Instant.parse(text(manifest, "collected_utc"));
            basis = "response_received";
        } else throw new IllegalArgumentException("Unsupported population source");
        byte[] raw = Files.readAllBytes(dir.resolve("population.json"));
        String sha = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(raw));
        JsonNode response = mapper.readTree(raw);
        if (!"INFO-000".equals(text(response.path("RESULT"), "RESULT.CODE"))) throw new IllegalArgumentException("API result is not successful");
        JsonNode city = response.path("CITYDATA"), rows = city.path("LIVE_PPLTN_STTS");
        if (!"POI009".equals(text(city, "AREA_CD")) || !rows.isArray() || rows.size() != 1)
            throw new IllegalArgumentException("Unexpected place or population observations");
        JsonNode row = rows.get(0);
        if (!"POI009".equals(text(row, "AREA_CD"))) throw new IllegalArgumentException("Observation place mismatch");
        Instant observed = LocalDateTime.parse(text(row, "PPLTN_TIME"), SEOUL_TIME).atZone(ZoneId.of("Asia/Seoul")).toInstant();
        int min = nonnegative(row, "AREA_PPLTN_MIN"), max = nonnegative(row, "AREA_PPLTN_MAX");
        if (min > max) throw new IllegalArgumentException("Invalid population range");
        var existing = jdbc.query("SELECT population_min, population_max FROM population_observation WHERE area_code=? AND observed_at=?",
                (rs, n) -> new Range(rs.getInt(1), rs.getInt(2)), "POI009", java.sql.Timestamp.from(observed));
        String outcome;
        if (existing.isEmpty()) {
            jdbc.update("INSERT INTO population_observation VALUES (?, ?, ?, ?, ?, ?)", "POI009", java.sql.Timestamp.from(observed), min, max,
                    java.sql.Timestamp.from(collected), run);
            outcome = "inserted";
        } else {
            if (existing.get(0).min() != min || existing.get(0).max() != max)
                throw new IllegalArgumentException("Conflicting population range for same observation time");
            outcome = "duplicate";
        }
        jdbc.update("INSERT INTO population_import_run (id, source_run, source_kind, area_code, observed_at, collected_at, collected_time_basis, raw_sha256, outcome, stored_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)", id, run, mode, "POI009",
                java.sql.Timestamp.from(observed), java.sql.Timestamp.from(collected), basis, sha, outcome);
        return new Result(outcome, observed, collected, min, max, basis);
    }

    private static String text(JsonNode node, String field) {
        JsonNode value = node.path(field);
        if (!value.isString() || value.asText().isBlank()) throw new IllegalArgumentException("Missing text field: " + field);
        return value.asText();
    }

    private static int nonnegative(JsonNode node, String field) {
        String value = text(node, field);
        if (!value.matches("[0-9]+")) throw new IllegalArgumentException("Invalid population field: " + field);
        try { return Integer.parseInt(value); }
        catch (NumberFormatException ex) { throw new IllegalArgumentException("Population exceeds integer range"); }
    }

    private record Range(int min, int max) {}
    public record Result(String outcome, Instant observedAt, Instant collectedAt, int min, int max, String timeBasis) {}
}
