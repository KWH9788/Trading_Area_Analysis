package kr.seoul.trading;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Instant;
import java.util.HashSet;
import java.util.HexFormat;
import java.util.Set;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Imports only D1's selected records; a probe is not a complete source scan. */
@Service
public class QuarterlyProbeImport {
    private static final Set<String> AREAS = Set.of("3110002", "3110003");
    private static final Set<String> QUARTERS = Set.of("20251", "20252");
    private static final String INDUSTRY = "CS100010";
    private final JdbcTemplate jdbc;
    private final JsonMapper mapper;

    public QuarterlyProbeImport(JdbcTemplate jdbc, JsonMapper mapper) {
        this.jdbc = jdbc;
        this.mapper = mapper;
    }

    @Transactional(rollbackFor = Exception.class)
    public Result importProbe(Path dir, UUID importId) throws IOException, NoSuchAlgorithmException {
        return importProbe(dir, importId, new Progress());
    }

    @Transactional(rollbackFor = Exception.class)
    public Result importProbe(Path dir, UUID importId, Progress progress) throws IOException, NoSuchAlgorithmException {
        String probeId = dir.getFileName().toString();
        if (!probeId.matches("[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}")) throw new IllegalArgumentException("Invalid probe directory name");
        JsonNode manifest = mapper.readTree(Files.readAllBytes(dir.resolve("run.json")));
        Instant collectedAt = Instant.parse(required(manifest, "started_utc"));
        JsonNode entries = manifest.path("results");
        if (!"bounded_probe".equals(required(manifest, "mode")) || !entries.isArray() || entries.size() != 4)
            throw new IllegalArgumentException("Invalid probe manifest");
        Set<String> groups = new HashSet<>();
        Set<String> selected = new HashSet<>();
        int pages = 0, read = 0, added = 0, duplicates = 0;
        boolean pagesComplete = true;
        for (JsonNode entry : entries) {
            String source = required(entry, "source"), quarter = required(entry, "quarter");
            if (!(source.equals("sales") || source.equals("stores")) || !QUARTERS.contains(quarter)
                    || !groups.add(source + quarter) || !"targets_found".equals(required(entry, "status")))
                throw new IllegalArgumentException("Probe is incomplete or has invalid source/quarter");
            int pageCount = entry.path("pages").asInt(-1), pageSize = manifest.path("page_size").asInt(-1);
            if (pageCount < 1 || pageCount > 100 || pageSize != 1000) throw new IllegalArgumentException("Invalid paging");
            boolean groupComplete = entry.path("complete_scan").isBoolean() && entry.path("complete_scan").booleanValue();
            pagesComplete &= groupComplete;
            long groupTotal = groupComplete ? entry.path("total").asLong(-1) : -1;
            long groupRows = 0;
            if (groupComplete && (groupTotal <= (long) (pageCount - 1) * pageSize || groupTotal > (long) pageCount * pageSize))
                throw new IllegalArgumentException("Invalid complete scan total");
            String service = source.equals("sales") ? "VwsmTrdarSelngQq" : "VwsmTrdarStorQq";
            for (int page = 0; page < pageCount; page++) {
                int first = page * pageSize + 1, last = first + pageSize - 1;
                String filename = source + "-" + quarter + "-" + first + "-" + last + ".json";
                byte[] raw = Files.readAllBytes(dir.resolve(filename));
                String sha = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(raw));
                JsonNode response = mapper.readTree(raw).path(service);
                JsonNode rows = response.path("row");
                if (!"INFO-000".equals(response.path("RESULT").path("CODE").asText()) || !rows.isArray() || rows.isEmpty())
                    throw new IllegalArgumentException("Invalid source page");
                if (groupComplete && (response.path("list_total_count").asLong(-1) != groupTotal
                        || rows.size() != Math.min((long) pageSize, groupTotal - (long) page * pageSize)))
                    throw new IllegalArgumentException("Incomplete page or inconsistent source total");
                groupRows += rows.size();
                pages++;
                progress.pages++;
                for (JsonNode row : rows) {
                    read++;
                    progress.readRows++;
                    if (!quarter.equals(required(row, "STDR_YYQU_CD"))) throw new IllegalArgumentException("Unexpected period");
                    String area = required(row, "TRDAR_CD"), industry = required(row, "SVC_INDUTY_CD");
                    if (!AREAS.contains(area) || !INDUSTRY.equals(industry)) {
                        progress.outsideSelection++;
                        continue;
                    }
                    String identity = source + quarter + area + industry;
                    if (!selected.add(identity)) throw new IllegalArgumentException("Duplicate target in probe");
                    String[] fields = source.equals("sales") ? new String[]{"THSMON_SELNG_AMT", "THSMON_SELNG_CO"}
                            : new String[]{"SIMILR_INDUTY_STOR_CO", "STOR_CO", "FRC_STOR_CO"};
                    for (String field : fields) {
                        JsonNode value = row.path(field);
                        if (!value.isNumber() || value.decimalValue().signum() < 0)
                            throw new IllegalArgumentException("Missing or invalid target value: " + field);
                        try {
                            value.decimalValue().toBigIntegerExact().longValueExact();
                        } catch (ArithmeticException ex) {
                            throw new IllegalArgumentException("Non-integral or out-of-range target value: " + field);
                        }
                    }
                    if (source.equals("stores") && row.path("SIMILR_INDUTY_STOR_CO").decimalValue()
                            .compareTo(row.path("STOR_CO").decimalValue().add(row.path("FRC_STOR_CO").decimalValue())) != 0)
                        throw new IllegalArgumentException("Store counts do not reconcile");
                    String json = mapper.writeValueAsString(row);
                    var existing = jdbc.query("SELECT raw_json, probe_id, raw_sha256 FROM quarterly_observation WHERE source=? AND quarter=? AND area_code=? AND industry_code=?",
                            (rs, i) -> new Existing(rs.getString(1), rs.getString(2), rs.getString(3)), source, quarter, area, industry);
                    if (!existing.isEmpty()) {
                        var previous = existing.get(0);
                        if (!mapper.readTree(previous.json()).equals(row)) {
                            progress.conflict = new Conflict(source, quarter, area, industry, previous.probeId(), previous.sha(), probeId, filename, sha);
                            throw new IllegalArgumentException("Conflicting observation; review source version");
                        }
                        duplicates++;
                        progress.duplicates++;
                    } else {
                        jdbc.update("INSERT INTO quarterly_observation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", source, quarter, area, industry,
                                json, filename, sha, probeId, java.sql.Timestamp.from(collectedAt));
                        added++;
                        progress.inserts++;
                    }
                }
            }
            if (groupComplete && groupRows != groupTotal) throw new IllegalArgumentException("Incomplete source scan");
        }
        if (selected.size() != 8) throw new IllegalArgumentException("Expected target rows not present");
        Integer calls = optionalNonnegative(manifest, "actual_calls"), retries = optionalNonnegative(manifest, "retry_count");
        if (calls != null && calls < pages) throw new IllegalArgumentException("API calls fewer than stored pages");
        if (calls != null && retries != null && retries > calls) throw new IllegalArgumentException("Invalid retry count");
        jdbc.update("INSERT INTO quarterly_import_run (id, probe_id, imported_at, pages, read_rows, inserted_rows, duplicate_rows, outside_selection, api_calls, api_retries, scan_status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", importId,
                probeId, java.sql.Timestamp.from(Instant.now()), pages, read, added, duplicates, read - selected.size(),
                calls, retries, pagesComplete ? "pages_read" : "partial");
        return new Result(pages, read, added, duplicates, read - selected.size(), pagesComplete);
    }

    private static String required(JsonNode node, String field) {
        JsonNode value = node.path(field);
        if (!value.isString() || value.asText().isBlank()) throw new IllegalArgumentException("Missing field: " + field);
        return value.asText();
    }

    private static Integer optionalNonnegative(JsonNode node, String field) {
        JsonNode value = node.path(field);
        if (value.isMissingNode() || value.isNull()) return null;
        if (!value.isIntegralNumber() || !value.canConvertToInt() || value.intValue() < 0)
            throw new IllegalArgumentException("Invalid count: " + field);
        return value.intValue();
    }

    public record Result(int pages, int readRows, int inserted, int duplicates, int outsideSelection, boolean pagesComplete) {}

    public static class Progress {
        int pages, readRows, inserts, duplicates, outsideSelection;
        Conflict conflict;
    }
    private record Existing(String json, String probeId, String sha) {}
    public record Conflict(String source, String quarter, String area, String industry, String existingProbe,
                           String existingSha, String incomingProbe, String filename, String incomingSha) {}
}
