package kr.seoul.trading;

import java.time.Instant;
import java.util.Optional;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Reads observation time separately from the last successfully imported response time. */
@Service
public class PopulationStatus {
    static final long MAX_AGE_SECONDS = 3600;

    private final JdbcTemplate jdbc;
    public PopulationStatus(JdbcTemplate jdbc) { this.jdbc = jdbc; }

    @Transactional(readOnly = true)
    public Result read() {
        return read("POI009");
    }

    @Transactional(readOnly = true)
    public Result read(String areaCode) {
        var observations = jdbc.query("SELECT observed_at, population_min, population_max FROM population_observation "
                        + "WHERE area_code=? ORDER BY observed_at DESC LIMIT 1",
                (rs, i) -> new Observation(rs.getTimestamp(1).toInstant(), rs.getInt(2), rs.getInt(3)), areaCode);
        var responses = jdbc.query("SELECT collected_at, collected_time_basis FROM population_import_run "
                        + "WHERE area_code=? ORDER BY collected_at DESC, id DESC LIMIT 1",
                (rs, i) -> new Response(rs.getTimestamp(1).toInstant(), rs.getString(2)), areaCode);
        return new Result(observations.stream().findFirst(), responses.stream().findFirst());
    }

    static String freshness(long ageSeconds) {
        if (ageSeconds < 0) return "future_time";
        return ageSeconds <= MAX_AGE_SECONDS ? "within_window" : "stale";
    }

    public record Observation(Instant observedAt, int min, int max) {}
    public record Response(Instant collectedAt, String timeBasis) {}
    public record Result(Optional<Observation> latestObservation, Optional<Response> latestImportedResponse) {}
}
