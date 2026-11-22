package kr.seoul.trading;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.DayOfWeek;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.EnumSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Stream;
import org.springframework.context.annotation.Profile;
import org.springframework.jdbc.core.namedparam.NamedParameterJdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.annotation.Transactional;

@Service
@Profile("dashboard")
public class DongPopulation {
    private static final ZoneId SEOUL = ZoneId.of("Asia/Seoul");
    private static final DateTimeFormatter SOURCE_DATE = DateTimeFormatter.BASIC_ISO_DATE;
    static final List<Age> AGES = List.of(new Age(0, "0~9세"), new Age(10, "10~14세"),
            new Age(15, "15~19세"), new Age(20, "20~24세"), new Age(25, "25~29세"),
            new Age(30, "30~34세"), new Age(35, "35~39세"), new Age(40, "40~44세"),
            new Age(45, "45~49세"), new Age(50, "50~54세"), new Age(55, "55~59세"),
            new Age(60, "60~64세"), new Age(65, "65~69세"), new Age(70, "70세 이상"));

    private final NamedParameterJdbcTemplate jdbc;

    public DongPopulation(NamedParameterJdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    @Transactional(readOnly = true, isolation = Isolation.REPEATABLE_READ)
    public Result read(List<Integer> ages, String sex, List<Integer> days, int start, int end) {
        var ageGroups = AGES.stream().filter(age -> ages.contains(age.from())).toList();
        if (ageGroups.isEmpty() || ageGroups.size() != ages.size()
                || !List.of("all", "female", "male").contains(sex)
                || days.isEmpty() || days.stream().anyMatch(day -> day < 1 || day > 7)
                || days.stream().distinct().count() != days.size() || start < 0 || start >= end || end > 24) {
            throw new IllegalArgumentException("Invalid dong population filter");
        }
        var weekdays = EnumSet.noneOf(DayOfWeek.class);
        days.forEach(day -> weekdays.add(DayOfWeek.of(day)));

        String latest = jdbc.getJdbcTemplate().queryForObject(
                "SELECT max(\"일자\") FROM dong_raw.population_250m", String.class);
        if (latest == null) return new Result(null, null, null, List.of());
        LocalDate periodEnd = LocalDate.parse(latest, SOURCE_DATE);
        LocalDate periodStart = periodEnd.minusDays(55);
        var columns = ageGroups.stream().flatMap(age -> switch (sex) {
            case "female" -> Stream.of("여자 " + age.label());
            case "male" -> Stream.of("남자 " + age.label());
            default -> Stream.of("여자 " + age.label(), "남자 " + age.label());
        }).map(DongPopulation::numeric).toList();
        var parameters = Map.of("firstDate", periodStart.format(SOURCE_DATE), "latest", latest,
                "month", latest.substring(0, 6), "days", days, "start", start, "end", end, "hours", end - start);

        var dongs = new LinkedHashMap<String, Observations>();
        jdbc.query("""
                WITH hours AS (
                    SELECT btrim("행정동코드") AS code, "일자"::date AS observed_date,
                           "시간"::integer AS hour, %s AS target, %s AS total
                    FROM dong_raw.population_250m
                    WHERE "일자" <= :latest AND "시간"::integer >= :start AND "시간"::integer < :end
                ), daily AS (
                    SELECT code, observed_date, EXTRACT(ISODOW FROM observed_date)::integer AS day,
                           AVG(target) AS target, AVG(total) AS total
                    FROM hours
                    WHERE EXTRACT(ISODOW FROM observed_date)::integer IN (:days)
                    GROUP BY code, observed_date
                    HAVING COUNT(*) = :hours AND COUNT(DISTINCT hour) = :hours
                        AND COUNT(target) = :hours AND COUNT(total) = :hours
                ), names AS (
                    SELECT c.dong_code AS code, c.dong_name, c.district_name
                    FROM dong_raw.dong_codes c WHERE c.base_month = (
                        SELECT max(base_month) FROM dong_raw.dong_codes WHERE base_month <= :month
                    )
                ), dongs AS (
                    SELECT code, dong_name, district_name FROM names
                    UNION ALL
                    SELECT DISTINCT btrim(p."행정동코드"), NULL, NULL
                    FROM dong_raw.population_250m p
                    WHERE p."일자" >= :firstDate AND p."일자" <= :latest AND NOT EXISTS (
                        SELECT 1 FROM names WHERE code = btrim(p."행정동코드")
                    )
                ), by_day AS (
                    SELECT code, day, COUNT(*)::integer AS valid_days, MAX(observed_date) AS last_date,
                           AVG(target) AS target, AVG(total) AS total
                    FROM daily WHERE observed_date >= CAST(:firstDate AS date) GROUP BY code, day
                ), previous AS (
                    SELECT DISTINCT ON (code, day) code, day, observed_date, target, total
                    FROM daily WHERE observed_date < CAST(:firstDate AS date)
                    ORDER BY code, day, observed_date DESC
                )
                SELECT d.code, d.dong_name, d.district_name, b.day, b.valid_days, b.last_date, b.target, b.total,
                       p.day AS previous_day, p.observed_date, p.target AS previous_target, p.total AS previous_total
                FROM dongs d LEFT JOIN (
                    SELECT code, day FROM by_day UNION SELECT code, day FROM previous
                ) k USING (code)
                LEFT JOIN by_day b USING (code, day) LEFT JOIN previous p USING (code, day)
                ORDER BY d.code, k.day
                """.formatted(String.join(" + ", columns), numeric("생활인구합계")), parameters, rs -> {
            var code = rs.getString("code");
            var name = rs.getString("dong_name");
            var district = rs.getString("district_name");
            var observations = dongs.computeIfAbsent(code, ignored -> new Observations(code, name, district));
            if (rs.getInt("day") != 0) {
                var day = DayOfWeek.of(rs.getInt("day"));
                observations.current.put(day, new DayResult(day.getValue(), rs.getInt("valid_days"),
                        rs.getObject("last_date", LocalDate.class), rs.getBigDecimal("target"), rs.getBigDecimal("total")));
            }
            if (rs.getInt("previous_day") != 0) {
                var day = DayOfWeek.of(rs.getInt("previous_day"));
                observations.previous.put(day, new DayResult(day.getValue(), 1,
                        rs.getObject("observed_date", LocalDate.class), rs.getBigDecimal("previous_target"),
                        rs.getBigDecimal("previous_total")));
            }
        });

        var areas = dongs.values().stream().map(dong -> dong.result(weekdays)).toList();
        return new Result(periodStart, periodEnd, ChronoUnit.DAYS.between(periodEnd, LocalDate.now(SEOUL)), areas);
    }

    private static String numeric(String column) {
        // Column names come only from the source schema and the age/sex allowlist.
        return "CASE WHEN btrim(\"%1$s\") ~ '^[0-9]+([.][0-9]+)?$' THEN btrim(\"%1$s\")::numeric END"
                .formatted(column);
    }

    private record Observations(String code, String name, String district,
                                Map<DayOfWeek, DayResult> current, Map<DayOfWeek, DayResult> previous) {
        Observations(String code, String name, String district) {
            this(code, name, district, new LinkedHashMap<>(), new LinkedHashMap<>());
        }

        Dong result(EnumSet<DayOfWeek> days) {
            var byDay = new ArrayList<DayResult>();
            LocalDate last = null;
            BigDecimal target = BigDecimal.ZERO;
            BigDecimal total = BigDecimal.ZERO;
            for (var day : days) {
                var value = current.get(day);
                if (value == null) {
                    byDay.add(new DayResult(day.getValue(), 0, null, null, null));
                    continue;
                }
                byDay.add(value);
                target = target.add(value.targetMean());
                total = total.add(value.totalMean());
                if (last == null || last.isBefore(value.lastObservedOn())) last = value.lastObservedOn();
            }
            boolean complete = current.size() == days.size();
            BigDecimal mean = complete ? target.divide(BigDecimal.valueOf(days.size()), 8, RoundingMode.HALF_UP) : null;
            BigDecimal share = complete && total.signum() != 0 ? target.divide(total, 8, RoundingMode.HALF_UP) : null;
            String status = current.isEmpty() ? "missing" : complete ? "ok" : "insufficient_weekdays";
            return new Dong(code, name, district, status, mean, share, last, byDay,
                    current.isEmpty() ? List.copyOf(previous.values()) : List.of());
        }
    }

    public record Age(int from, String label) {}
    public record Result(LocalDate periodStart, LocalDate periodEnd, Long ageDays, List<Dong> dongs) {}
    public record Dong(String code, String name, String district, String status, BigDecimal targetMean,
                       BigDecimal targetShare, LocalDate lastObservedOn, List<DayResult> weekdays,
                       List<DayResult> previous) {}
    public record DayResult(int weekday, int validDays, LocalDate lastObservedOn, BigDecimal targetMean,
                            BigDecimal totalMean) {}
}
