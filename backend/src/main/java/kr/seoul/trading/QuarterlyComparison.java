package kr.seoul.trading;

import java.time.Instant;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;
import org.springframework.jdbc.core.namedparam.NamedParameterJdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

@Service
public class QuarterlyComparison {
    static final String INPUT_VERSION = "d7-quarter-input-v1";

    private final NamedParameterJdbcTemplate jdbc;
    private final JsonMapper mapper;

    public QuarterlyComparison(NamedParameterJdbcTemplate jdbc, JsonMapper mapper) {
        this.jdbc = jdbc;
        this.mapper = mapper;
    }

    @Transactional(readOnly = true)
    public Result read(String quarter, String industryCode, List<String> areas) {
        var rows = jdbc.query("""
                SELECT area_code, source, raw_json, collected_at FROM quarterly_observation
                WHERE quarter=:quarter AND industry_code=:industry
                  AND area_code IN (:areas) AND probe_id=:version
                """, Map.of("quarter", quarter, "industry", industryCode, "areas", areas, "version", INPUT_VERSION),
                (rs, rowNumber) -> new Row(rs.getString(1), rs.getString(2),
                        mapper.readTree(rs.getString(3)), rs.getTimestamp(4).toInstant()));
        var byArea = rows.stream().collect(Collectors.groupingBy(Row::area));
        var candidates = areas.stream().map(area -> summarize(area, byArea.getOrDefault(area, List.of()))).toList();
        return new Result(combine(candidates.stream().map(Candidate::status).toList()),
                INPUT_VERSION, quarter, industryCode, candidates);
    }

    private static Candidate summarize(String area, List<Row> rows) {
        var saleRow = rows.stream().filter(row -> row.source().equals("sales")).findFirst().orElse(null);
        var storeRow = rows.stream().filter(row -> row.source().equals("stores")).findFirst().orElse(null);
        var sales = saleRow == null ? null : new Sales(saleRow.value("THSMON_SELNG_AMT"),
                saleRow.value("THSMON_SELNG_CO"), saleRow.collectedAt());
        var stores = storeRow == null ? null : new Stores(storeRow.value("SIMILR_INDUTY_STOR_CO"),
                storeRow.value("STOR_CO"), storeRow.value("FRC_STOR_CO"), storeRow.collectedAt());
        var salesStatus = sales == null ? "missing" : completeness(sales.amountWon(), sales.transactions());
        var storesStatus = stores == null ? "missing" : completeness(stores.total(), stores.general(), stores.franchise());
        return new Candidate(area, combine(List.of(salesStatus, storesStatus)), salesStatus, storesStatus, sales, stores);
    }

    private static String completeness(Long... values) {
        return combine(Arrays.stream(values).map(value -> value == null ? "missing" : "ok").toList());
    }

    private static String combine(List<String> states) {
        if (states.stream().allMatch("ok"::equals)) return "ok";
        if (states.stream().allMatch("missing"::equals)) return "missing";
        return "partial";
    }

    private record Row(String area, String source, JsonNode values, Instant collectedAt) {
        Long value(String field) {
            var node = values.path(field);
            return node.isIntegralNumber() && node.canConvertToLong() && node.asLong() >= 0 ? node.asLong() : null;
        }
    }

    public record Result(String status, String inputVersion, String quarter, String industryCode,
                         List<Candidate> candidates) {}
    public record Candidate(String areaCode, String status, String salesStatus, String storesStatus,
                            Sales sales, Stores stores) {}
    public record Sales(Long amountWon, Long transactions, Instant collectedAt) {}
    public record Stores(Long total, Long general, Long franchise, Instant collectedAt) {}
}
