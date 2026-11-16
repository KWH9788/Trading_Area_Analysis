package kr.seoul.trading;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.HashSet;
import java.util.Set;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Compares stored target observations with their named raw pages without writing either. */
@Service
public class QuarterlyProbeVerify {
    private final JdbcTemplate jdbc;
    private final JsonMapper mapper;

    public QuarterlyProbeVerify(JdbcTemplate jdbc, JsonMapper mapper) {
        this.jdbc = jdbc;
        this.mapper = mapper;
    }

    @Transactional(readOnly = true)
    public int verify(Path dir) throws IOException, NoSuchAlgorithmException {
        String probeId = dir.getFileName().toString();
        if (!probeId.matches("[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}"))
            throw new IllegalArgumentException("Invalid probe directory name");
        var records = jdbc.query("SELECT source, quarter, area_code, industry_code, raw_json, raw_file, raw_sha256 "
                        + "FROM quarterly_observation WHERE probe_id=?",
                (rs, i) -> new Record(rs.getString(1), rs.getString(2), rs.getString(3), rs.getString(4),
                        rs.getString(5), rs.getString(6), rs.getString(7)), probeId);
        if (records.size() != 8) throw new IllegalStateException("Expected eight stored observations for probe");
        Set<String> identities = new HashSet<>();
        for (Record record : records) {
            if (!Set.of("20251", "20252").contains(record.quarter())
                    || !Set.of("3110002", "3110003").contains(record.area())
                    || !"CS100010".equals(record.industry())
                    || !identities.add(record.source() + ":" + record.quarter() + ":" + record.area()))
                throw new IllegalStateException("Unexpected stored identity");
            String service = switch (record.source()) {
                case "sales" -> "VwsmTrdarSelngQq";
                case "stores" -> "VwsmTrdarStorQq";
                default -> throw new IllegalStateException("Unexpected source");
            };
            if (!record.file().matches(record.source() + "-" + record.quarter() + "-[0-9]+-[0-9]+\\.json"))
                throw new IllegalStateException("Invalid raw filename");
            byte[] bytes = Files.readAllBytes(dir.resolve(record.file()));
            String sha = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
            if (!sha.equals(record.sha())) throw new IllegalStateException("Raw page hash mismatch");
            JsonNode rows = mapper.readTree(bytes).path(service).path("row");
            if (!rows.isArray()) throw new IllegalStateException("Missing raw rows");
            JsonNode match = null;
            for (JsonNode row : rows) {
                if (record.quarter().equals(row.path("STDR_YYQU_CD").asText())
                        && record.area().equals(row.path("TRDAR_CD").asText())
                        && record.industry().equals(row.path("SVC_INDUTY_CD").asText())) {
                    if (match != null) throw new IllegalStateException("Duplicate target in raw page");
                    match = row;
                }
            }
            if (match == null || !match.equals(mapper.readTree(record.json())))
                throw new IllegalStateException("Stored observation differs from raw row");
        }
        return records.size();
    }

    private record Record(String source, String quarter, String area, String industry,
                          String json, String file, String sha) {}
}
