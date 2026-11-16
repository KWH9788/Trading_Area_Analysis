package kr.seoul.trading;

import java.time.Instant;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;
import org.springframework.transaction.annotation.Transactional;

/** Persists run metadata; it does not collect or interpret source data. */
@Repository
public class CollectionRuns {
    private final JdbcTemplate jdbc;

    public CollectionRuns(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public void start(UUID id, String source, Instant startedAt) {
        jdbc.update("INSERT INTO collection_run (id, source, started_at, status) VALUES (?, ?, ?, 'running')",
                id, source, java.sql.Timestamp.from(startedAt));
    }

    public boolean finish(UUID id, String status, Instant finishedAt) {
        if (!status.equals("success") && !status.equals("partial") && !status.equals("failed")) {
            throw new IllegalArgumentException("Invalid final status");
        }
        return jdbc.update("UPDATE collection_run SET status = ?, finished_at = ? WHERE id = ? AND status = 'running'",
                status, java.sql.Timestamp.from(finishedAt), id) == 1;
    }

    public boolean fail(UUID id, String reason, Instant finishedAt) {
        return fail(id, reason, finishedAt, null);
    }

    @Transactional
    public boolean fail(UUID id, String reason, Instant finishedAt, QuarterlyProbeImport.Progress progress) {
        if (!java.util.Set.of("input_unavailable", "invalid_data", "database_error", "unexpected_error").contains(reason))
            throw new IllegalArgumentException("Invalid failure category");
        int updated = jdbc.update("UPDATE collection_run SET status = 'failed', failure_reason = ?, finished_at = ?, "
                        + "attempted_pages=?, attempted_read_rows=?, attempted_inserts=?, attempted_duplicates=?, attempted_outside_selection=? "
                        + "WHERE id = ? AND status = 'running'",
                reason, java.sql.Timestamp.from(finishedAt), progress == null ? null : progress.pages,
                progress == null ? null : progress.readRows, progress == null ? null : progress.inserts,
                progress == null ? null : progress.duplicates, progress == null ? null : progress.outsideSelection, id);
        if (updated == 1 && progress != null && progress.conflict != null) {
            var conflict = progress.conflict;
            jdbc.update("INSERT INTO quarterly_observation_conflict VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    id, conflict.source(), conflict.quarter(), conflict.area(), conflict.industry(), conflict.existingProbe(),
                    conflict.existingSha(), conflict.incomingProbe(), conflict.filename(), conflict.incomingSha());
        }
        return updated == 1;
    }
}
