package kr.seoul.trading;

import java.math.BigDecimal;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.IntStream;
import org.springframework.context.annotation.Profile;
import org.springframework.jdbc.core.namedparam.NamedParameterJdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.annotation.Transactional;

@Service
@Profile("dashboard")
public class DongIndustry {
    private static final List<String> DETAIL_KEYS = List.of("sales", "transactions", "total_stores",
            "opening_rate", "closing_rate", "per_transaction", "franchises");
    private static final int TREND_QUARTERS = 8;
    private static final String VALID_STORES = """
            "전체_점포_수" ~ '^[0-9]+$' AND "일반_점포_수" ~ '^[0-9]+$' AND "프랜차이즈_점포_수" ~ '^[0-9]+$'
            """;
    private final NamedParameterJdbcTemplate jdbc;

    public DongIndustry(NamedParameterJdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public Catalog catalog() {
        var entries = jdbc.getJdbcTemplate().query("""
                WITH quarter AS (
                    SELECT MAX("기준_년분기_코드") AS code FROM (
                        SELECT "기준_년분기_코드" FROM dong_raw.stores_2026
                        INTERSECT SELECT "기준_년분기_코드" FROM dong_raw.sales_2026
                    ) common
                )
                SELECT q.code, s."서비스_업종_코드", MIN(s."서비스_업종_코드_명")
                FROM quarter q JOIN dong_raw.stores_2026 s ON q.code = s."기준_년분기_코드"
                WHERE CASE WHEN %s THEN s."전체_점포_수"::bigint =
                    s."일반_점포_수"::bigint + s."프랜차이즈_점포_수"::bigint ELSE FALSE END
                GROUP BY q.code, s."서비스_업종_코드"
                HAVING COUNT(DISTINCT s."서비스_업종_코드_명") = 1
                ORDER BY s."서비스_업종_코드"
                """.formatted(VALID_STORES), (rs, row) -> new CatalogRow(rs.getString(1),
                        new Industry(rs.getString(2), rs.getString(3))));
        return new Catalog(entries.isEmpty() ? null : entries.getFirst().quarter(),
                entries.stream().map(CatalogRow::industry).toList(), DongPopulation.AGES);
    }

    public List<Metrics> read(String quarter, String industry) {
        if (!quarter.matches("[0-9]{4}[1-4]") || !industry.matches("[A-Z]{2}[0-9]{6}")) {
            throw new IllegalArgumentException("Invalid dong industry filter");
        }
        return jdbc.query("""
                WITH stores AS (
                    SELECT "행정동_코드" AS code, CASE WHEN %s THEN
                        CASE WHEN "전체_점포_수"::bigint = "일반_점포_수"::bigint + "프랜차이즈_점포_수"::bigint
                             THEN "전체_점포_수"::bigint END END AS stores
                    FROM dong_raw.stores_2026 WHERE "기준_년분기_코드" = :quarter AND "서비스_업종_코드" = :industry
                ), sales AS (
                    SELECT "행정동_코드" AS code, CASE WHEN "당월_매출_금액" ~ '^[0-9]+$'
                             THEN "당월_매출_금액"::bigint END AS sales
                    FROM dong_raw.sales_2026 WHERE "기준_년분기_코드" = :quarter AND "서비스_업종_코드" = :industry
                )
                SELECT code, stores, sales FROM stores FULL JOIN sales USING (code) ORDER BY code
                """.formatted(VALID_STORES), Map.of("quarter", quarter, "industry", industry),
                (rs, row) -> new Metrics(rs.getString("code"), rs.getObject("stores", Long.class),
                        rs.getObject("sales", Long.class)));
    }

    @Transactional(readOnly = true, isolation = Isolation.REPEATABLE_READ)
    public Detail detail(String industry, String quarter) {
        if (!industry.matches("[A-Z]{2}[0-9]{6}") || (quarter != null && !quarter.matches("[1-9][0-9]{3}[1-4]"))) {
            throw new IllegalArgumentException("Invalid dong industry detail filter");
        }
        var items = jdbc.query("""
                SELECT metric_key, display_name, unit FROM dong_stats.industry_display_items
                WHERE visible AND metric_key IN (:keys) ORDER BY display_order
                """, Map.of("keys", DETAIL_KEYS), (rs, row) -> new DisplayItem(
                        rs.getString("metric_key"), rs.getString("display_name"), rs.getString("unit")));
        Integer lastQuarter = quarter == null ? jdbc.queryForObject("""
                SELECT MAX(quarter) FROM dong_stats.industry_quarter WHERE industry = :industry
                """, Map.of("industry", industry), Integer.class) : Integer.valueOf(quarter);
        if (lastQuarter == null) return new Detail(List.of(), items, List.of());
        int ordinal = lastQuarter / 10 * 4 + lastQuarter % 10 - 1;
        var quarters = IntStream.rangeClosed(ordinal - TREND_QUARTERS + 1, ordinal)
                .mapToObj(index -> index / 4 * 10 + index % 4 + 1).toList();

        var history = new LinkedHashMap<String, Map<Integer, QuarterValues>>();
        jdbc.query("""
                SELECT dong_code, quarter, openings, closings, total_stores, small_denominator,
                       sales, transactions, opening_rate, closing_rate, per_transaction, franchises,
                       sales_percentile, transactions_percentile, total_stores_percentile,
                       opening_rate_percentile, closing_rate_percentile, per_transaction_percentile,
                       franchises_percentile
                FROM dong_stats.industry_quarter
                WHERE industry = :industry AND quarter IN (:quarters)
                ORDER BY dong_code, quarter
                """, Map.of("industry", industry, "quarters", quarters), rs -> {
            var values = new HashMap<String, Reading>();
            for (var item : items) {
                values.put(item.key(), new Reading(rs.getBigDecimal(item.key()),
                        rs.getBigDecimal(item.key() + "_percentile")));
            }
            var current = new QuarterValues(values, rs.getObject("openings", Long.class),
                    rs.getObject("closings", Long.class), rs.getObject("total_stores", Long.class),
                    rs.getObject("small_denominator", Boolean.class));
            history.computeIfAbsent(rs.getString("dong_code"), ignored -> new HashMap<>())
                    .put(rs.getInt("quarter"), current);
        });
        var dongs = history.entrySet().stream().map(entry ->
                summarize(entry.getKey(), entry.getValue(), quarters, items)).toList();
        return new Detail(quarters, items, dongs);
    }

    private static DongDetail summarize(String code, Map<Integer, QuarterValues> history, List<Integer> quarters,
                                       List<DisplayItem> items) {
        var current = history.get(quarters.getLast());
        var metrics = new LinkedHashMap<String, DetailMetric>();
        for (var item : items) {
            var trend = quarters.stream().map(quarter -> history.get(quarter))
                    .map(row -> row == null ? null : row.values().get(item.key()).value()).toList();
            var latest = current == null ? null : current.values().get(item.key());
            metrics.put(item.key(), new DetailMetric(trend.getLast(), latest == null ? null : latest.percentile(), trend));
        }
        return new DongDetail(code, current == null ? null : current.openings(),
                current == null ? null : current.closings(), current == null ? null : current.totalStores(),
                current == null ? null : current.smallDenominator(), metrics);
    }

    private record CatalogRow(String quarter, Industry industry) {}
    private record Reading(BigDecimal value, BigDecimal percentile) {}
    private record QuarterValues(Map<String, Reading> values, Long openings, Long closings,
                                 Long totalStores, Boolean smallDenominator) {}

    public record Catalog(String quarter, List<Industry> industries, List<DongPopulation.Age> ages) {}
    public record Industry(String code, String name) {}
    public record Metrics(String code, Long stores, Long sales) {}
    public record Detail(List<Integer> quarters, List<DisplayItem> items, List<DongDetail> dongs) {}
    public record DisplayItem(String key, String name, String unit) {}
    public record DongDetail(String code, Long openings, Long closings, Long totalStores, Boolean smallDenominator,
                             Map<String, DetailMetric> metrics) {}
    public record DetailMetric(BigDecimal value, BigDecimal percentile, List<BigDecimal> trend) {}
}
