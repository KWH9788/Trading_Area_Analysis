package kr.seoul.trading;

import java.time.Instant;
import java.util.List;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.annotation.Transactional;

@Service
public class StoreDirectory {
    private final JdbcTemplate jdbc;

    public StoreDirectory(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    @Transactional(readOnly = true, isolation = Isolation.REPEATABLE_READ)
    public Result read(String area) {
        var attempt = jdbc.query("""
                SELECT id, status, started_at, finished_at, failure_reason FROM collection_run
                WHERE source=? ORDER BY started_at DESC, id DESC LIMIT 1
                """, (rs, n) -> new Attempt(rs.getString(1), rs.getString(2), rs.getTimestamp(3).toInstant(),
                rs.getTimestamp(4) == null ? null : rs.getTimestamp(4).toInstant(), rs.getString(5)),
                "semas_store:" + area).stream().findFirst().orElse(null);
        var snapshot = jdbc.query("""
                SELECT run_id, collected_at, reference_month, boundary_sha256, source_count,
                       unmapped_count, outside_count, store_count FROM store_snapshot WHERE area_code=?
                """, (rs, n) -> new Snapshot(rs.getString(1), rs.getTimestamp(2).toInstant(), rs.getString(3),
                rs.getString(4), rs.getInt(5), rs.getInt(6), rs.getInt(7), rs.getInt(8)), area)
                .stream().findFirst().orElse(null);
        if (snapshot == null) {
            return new Result("missing", area, null, attempt, List.of());
        }
        var stores = jdbc.query("""
                SELECT business_id, name, branch_name, industry_code, industry_name, road_address, longitude, latitude
                FROM store_listing WHERE area_code=? AND run_id=(SELECT run_id FROM store_snapshot WHERE area_code=?)
                ORDER BY business_id
                """, (rs, n) -> new Store(rs.getString(1), rs.getString(2), rs.getString(3), rs.getString(4),
                rs.getString(5), rs.getString(6), rs.getDouble(7), rs.getDouble(8)), area, area);
        String status = snapshot.unmappedCount() > 0 ? "partial" : stores.isEmpty() ? "empty" : "ok";
        return new Result(status, area, snapshot, attempt, stores);
    }

    public record Result(String status, String areaCode, Snapshot snapshot, Attempt latestAttempt, List<Store> stores) {}
    public record Snapshot(String runId, Instant collectedAt, String referenceMonth, String boundarySha256,
                           int sourceCount, int unmappedCount, int outsideCount, int storeCount) {}
    public record Attempt(String runId, String status, Instant startedAt, Instant finishedAt, String failureReason) {}
    public record Store(String businessId, String name, String branchName, String industryCode,
                        String industryName, String roadAddress, double longitude, double latitude) {}
}
