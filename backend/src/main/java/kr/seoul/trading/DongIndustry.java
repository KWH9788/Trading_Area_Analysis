package kr.seoul.trading;

import java.util.List;
import java.util.Map;
import org.springframework.context.annotation.Profile;
import org.springframework.jdbc.core.namedparam.NamedParameterJdbcTemplate;
import org.springframework.stereotype.Service;

@Service
@Profile("dashboard")
public class DongIndustry {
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

    private record CatalogRow(String quarter, Industry industry) {}

    public record Catalog(String quarter, List<Industry> industries, List<DongPopulation.Age> ages) {}
    public record Industry(String code, String name) {}
    public record Metrics(String code, Long stores, Long sales) {}
}
