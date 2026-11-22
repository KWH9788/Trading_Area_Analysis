package kr.seoul.trading;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.Arrays;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.transaction.annotation.Transactional;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

@ActiveProfiles("dashboard")
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.NONE)
@EnabledIfEnvironmentVariable(named = "DONG_TEST_DB", matches = "1")
@Transactional
class DongDashboardPostgresTests {
    @Autowired JdbcTemplate jdbc;
    @Autowired DongPopulation population;
    @Autowired DongIndustry industry;

    @Test
    void comparesWeekdaysAndPreservesSuppressionZeroAndPreviousValues() {
        jdbc.execute("CREATE SCHEMA dong_raw");
        jdbc.execute("""
                CREATE TABLE dong_raw.population_250m (
                    "일자" text, "시간" text, "행정동코드" text, "생활인구합계" text,
                    "여자 20~24세" text, "여자 25~29세" text
                );
                CREATE TABLE dong_raw.dong_codes (base_month text, dong_code text, dong_name text, district_name text);
                INSERT INTO dong_raw.dong_codes VALUES
                    ('202610', '11110001', '균등 가중', '테스트구'),
                    ('202610', '11110002', '실제 0명', '테스트구'),
                    ('202610', '11110003', '이전 자료', '테스트구'),
                    ('202610', '11110004', '일요일 누락', '테스트구'),
                    ('202610', '11110005', '중복 관측', '테스트구');
                INSERT INTO dong_raw.population_250m
                SELECT d, h, code, total, first_age, second_age
                FROM (VALUES
                    ('20260906', ' 11110001', '200', '70', '30'),
                    ('20260912', '11110001 ', '20', '6', '4'),
                    ('20260919', '11110001', '60', '18', '12'),
                    ('20261003', '11110001', '200', '*', '25'),
                    ('20261031', '11110002', '0', '0', '0'),
                    ('20260829', '11110003', '200', '40', '20'),
                    ('20260912', '11110004', '80', '21', '19')
                ) AS samples(d, code, total, first_age, second_age)
                CROSS JOIN (VALUES ('14'), ('15')) AS hours(h);
                INSERT INTO dong_raw.population_250m VALUES
                    ('20260912', '16', '11110001', '999', '999', '0'),
                    ('20260926', '14', '11110001', '999', '999', '0'),
                    ('20261031', '14', '11110005', '999', '999', '0'),
                    ('20261031', '14', '11110005', '999', '999', '0');
                """);

        var result = population.read(List.of(20, 25), "female", List.of(6, 7), 14, 16);
        assertEquals(LocalDate.of(2026, 9, 6), result.periodStart());
        assertEquals(LocalDate.of(2026, 10, 31), result.periodEnd());
        var both = result.dongs().get(0);
        assertEquals("ok", both.status());
        assertEquals(60, both.targetMean().intValueExact());
        assertEquals(0.5, both.targetShare().doubleValue());
        assertEquals(List.of(2, 1), both.weekdays().stream().map(DongPopulation.DayResult::validDays).toList());
        assertEquals(LocalDate.of(2026, 9, 19), both.lastObservedOn());

        var partial = result.dongs().get(3);
        assertEquals("insufficient_weekdays", partial.status());
        assertNull(partial.targetMean());
        assertEquals(List.of(1, 0), partial.weekdays().stream().map(DongPopulation.DayResult::validDays).toList());
        assertTrue(partial.previous().isEmpty());

        var saturday = population.read(List.of(20, 25), "female", List.of(6), 14, 16).dongs();
        assertEquals("ok", saturday.get(1).status());
        assertEquals(0, saturday.get(1).targetMean().intValueExact());
        assertNull(saturday.get(1).targetShare());
        assertEquals("missing", saturday.get(2).status());
        assertEquals(LocalDate.of(2026, 8, 29), saturday.get(2).previous().getFirst().lastObservedOn());
        assertEquals(60, saturday.get(2).previous().getFirst().targetMean().intValueExact());
        assertEquals("missing", saturday.get(4).status());
        assertTrue(saturday.get(4).previous().isEmpty());
        assertThrows(IllegalArgumentException.class, () -> population.read(List.of(21), "female", List.of(6), 14, 16));
        assertThrows(IllegalArgumentException.class, () -> population.read(List.of(20), "female", List.of(6), 17, 14));

        jdbc.execute("""
                INSERT INTO dong_raw.population_250m VALUES
                    ('20261101', '14', '11110001', '80', '20', '20'),
                    ('20261101', '14', '11110006', '60', '10', '10');
                INSERT INTO dong_raw.dong_codes VALUES ('202612', '11110006', '미래 동 이름', '테스트구');
                """);
        var refreshed = population.read(List.of(20, 25), "female", List.of(7), 14, 15);
        assertEquals(LocalDate.of(2026, 11, 1), refreshed.periodEnd());
        assertEquals("균등 가중", refreshed.dongs().getFirst().name());
        assertEquals(40, refreshed.dongs().getFirst().targetMean().intValueExact());
        assertEquals("11110006", refreshed.dongs().getLast().code());
        assertNull(refreshed.dongs().getLast().name());
    }

    @Test
    void catalogUsesCommonQuarterAndIndustryKeepsIndependentNulls() {
        jdbc.execute("CREATE SCHEMA dong_raw");
        jdbc.execute("""
                CREATE TABLE dong_raw.sales_2026 (
                    "기준_년분기_코드" text, "서비스_업종_코드" text, "행정동_코드" text, "당월_매출_금액" text
                );
                CREATE TABLE dong_raw.stores_2026 (
                    "기준_년분기_코드" text, "서비스_업종_코드" text, "서비스_업종_코드_명" text,
                    "행정동_코드" text, "전체_점포_수" text, "일반_점포_수" text, "프랜차이즈_점포_수" text
                );
                INSERT INTO dong_raw.sales_2026 VALUES
                    ('20262','CS100010','11110001','0'), ('20262','CS100010','11110002','90'),
                    ('20263','CS100010','11110001','10');
                INSERT INTO dong_raw.stores_2026 VALUES
                    ('20262','CS100010','커피·음료','11110001','9','6','3'),
                    ('20262','CS100010','커피·음료','11110003','0','0','0'),
                    ('20262','CS100011','업종2','11110001','3','2','1'),
                    ('20262','CS100012','업종3','11110001','3','2','2');
                """);

        var catalog = industry.catalog();
        assertEquals("20262", catalog.quarter());
        assertEquals(List.of("CS100010", "CS100011"), catalog.industries().stream().map(DongIndustry.Industry::code).toList());
        var metrics = industry.read("20262", "CS100010");
        assertEquals(9L, metrics.get(0).stores());
        assertEquals(0L, metrics.get(0).sales());
        assertNull(metrics.get(1).stores());
        assertEquals(90L, metrics.get(1).sales());
        assertEquals(0L, metrics.get(2).stores());
        assertNull(metrics.get(2).sales());
    }

    @Test
    void detailUsesVisibleItemsAndKeepsEightConsecutiveQuarterSlots() {
        jdbc.execute("CREATE SCHEMA dong_stats");
        jdbc.execute("""
                CREATE TABLE dong_stats.industry_display_items (
                    metric_key text, display_name text, unit text, display_order integer, visible boolean
                );
                INSERT INTO dong_stats.industry_display_items VALUES
                    ('transactions', '거래 건수', '건', 2, true),
                    ('sales', '추정매출', '원', 1, true),
                    ('opening_rate', '개업률', '%', 3, true),
                    ('franchises', '프랜차이즈 점포 수', '개', 4, false);
                CREATE TABLE dong_stats.industry_quarter (
                    dong_code text, quarter integer, industry text,
                    openings bigint, closings bigint, total_stores bigint, small_denominator boolean,
                    sales bigint, transactions bigint, opening_rate numeric, closing_rate numeric,
                    per_transaction numeric, franchises bigint,
                    sales_percentile numeric, transactions_percentile numeric, total_stores_percentile numeric,
                    opening_rate_percentile numeric, closing_rate_percentile numeric,
                    per_transaction_percentile numeric, franchises_percentile numeric
                );
                INSERT INTO dong_stats.industry_quarter
                    (dong_code, quarter, industry, sales, transactions, total_stores, opening_rate,
                     openings, closings, small_denominator, sales_percentile, opening_rate_percentile)
                VALUES ('11110515', 20242, 'CS100010', 7, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
                       ('11110515', 20243, 'CS100010', 50, NULL, NULL, NULL, NULL, NULL, NULL, 20, NULL),
                       ('11110515', 20251, 'CS100010', 0, NULL, NULL, NULL, NULL, NULL, NULL, 10, NULL),
                       ('11110515', 20262, 'CS100010', 120, 10, 8, 25, 2, 0, true, 90.25, 33.75),
                       ('11230515', 20262, 'CS100010', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
                       ('11110515', 20263, 'CS100001', 1, NULL, NULL, NULL, NULL, NULL, NULL, 50, NULL);
                """);

        var detail = industry.detail("CS100010", null);
        assertEquals(List.of(20243, 20244, 20251, 20252, 20253, 20254, 20261, 20262), detail.quarters());
        assertEquals(List.of("sales", "transactions", "opening_rate"),
                detail.items().stream().map(DongIndustry.DisplayItem::key).toList());
        var dong = detail.dongs().getFirst();
        assertEquals("11110515", dong.code());
        assertEquals(8L, dong.totalStores());
        assertEquals(2L, dong.openings());
        assertEquals(0L, dong.closings());
        assertTrue(dong.smallDenominator());
        assertEquals(new BigDecimal("90.25"), dong.metrics().get("sales").percentile());
        assertEquals(Arrays.asList(BigDecimal.valueOf(50), null, BigDecimal.ZERO, null, null, null, null,
                BigDecimal.valueOf(120)), dong.metrics().get("sales").trend());
        assertEquals(BigDecimal.valueOf(25), dong.metrics().get("opening_rate").value());
        assertNull(detail.dongs().getLast().metrics().get("sales").value());
        assertNull(detail.dongs().getLast().metrics().get("sales").percentile());
        assertEquals(BigDecimal.ZERO, industry.detail("CS100010", "20251").dongs()
                .getFirst().metrics().get("sales").value());
        assertTrue(industry.detail("CS999999", null).quarters().isEmpty());
        assertThrows(IllegalArgumentException.class, () -> industry.detail("CS100010", "20265"));
    }
}
