package kr.seoul.trading;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.UUID;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.jdbc.Sql;

import static org.junit.jupiter.api.Assertions.*;

@SpringBootTest
@Sql(scripts = "/schema.sql")
class QuarterlyProbeImportTests {
    @Autowired QuarterlyProbeImport importer;
    @Autowired QuarterlyProbeVerify verifier;
    @Autowired CollectionRuns runs;
    @Autowired JdbcTemplate jdbc;
    @TempDir Path temp;
    private final String probeId = "20251111T120000Z-" + UUID.randomUUID().toString().substring(0, 8);

    @AfterEach void clean() {
        jdbc.update("DELETE FROM quarterly_observation_conflict WHERE incoming_probe_id = ?", probeId);
        jdbc.update("DELETE FROM quarterly_import_run WHERE probe_id = ?", probeId);
        jdbc.update("DELETE FROM quarterly_observation WHERE probe_id = ?", probeId);
    }

    private Path makeProbe() throws Exception {
        Path dir = temp.resolve(probeId);
        Files.createDirectory(dir);
        StringBuilder entries = new StringBuilder();
        for (String source : new String[]{"sales", "stores"}) {
            for (String quarter : new String[]{"20251", "20252"}) {
                if (!entries.isEmpty()) entries.append(",");
                entries.append("{\"source\":\"").append(source).append("\",\"quarter\":\"").append(quarter)
                        .append("\",\"pages\":1,\"status\":\"targets_found\"}");
                String service = source.equals("sales") ? "VwsmTrdarSelngQq" : "VwsmTrdarStorQq";
                String metrics = source.equals("sales") ? "\"THSMON_SELNG_AMT\":100.0,\"THSMON_SELNG_CO\":0.0"
                        : "\"SIMILR_INDUTY_STOR_CO\":2.0,\"STOR_CO\":1.0,\"FRC_STOR_CO\":1.0";
                String row = "\"STDR_YYQU_CD\":\"" + quarter + "\",\"SVC_INDUTY_CD\":\"CS100010\"," + metrics;
                String json = "{\"" + service + "\":{\"RESULT\":{\"CODE\":\"INFO-000\"},\"row\":[{\"TRDAR_CD\":\"3110002\"," + row
                        + "},{\"TRDAR_CD\":\"3110003\"," + row + "}]}}";
                Files.writeString(dir.resolve(source + "-" + quarter + "-1-1000.json"), json);
            }
        }
        Files.writeString(dir.resolve("run.json"), "{\"mode\":\"bounded_probe\",\"started_utc\":\"2025-01-01T00:00:00Z\",\"page_size\":1000,\"results\":[" + entries + "]}");
        return dir;
    }

    @Test void importAndRepeatAreIdempotent() throws Exception {
        Path dir = makeProbe();
        var first = importer.importProbe(dir, UUID.randomUUID());
        assertEquals(8, first.inserted());
        assertEquals(0, first.duplicates());
        var second = importer.importProbe(dir, UUID.randomUUID());
        assertEquals(0, second.inserted());
        assertEquals(8, second.duplicates());
        assertEquals(8, jdbc.queryForObject("SELECT count(*) FROM quarterly_observation WHERE probe_id=?", Integer.class, probeId));
        assertEquals(2, jdbc.queryForObject("SELECT count(*) FROM quarterly_import_run WHERE probe_id=? AND scan_status='partial'", Integer.class, probeId));
    }

    @Test void verifyDetectsChangedDatabaseAndRawPage() throws Exception {
        Path dir = makeProbe();
        importer.importProbe(dir, UUID.randomUUID());
        assertEquals(8, verifier.verify(dir));
        jdbc.update("UPDATE quarterly_observation SET raw_json='{}' WHERE probe_id=? AND source='sales' AND quarter='20251' AND area_code='3110002'", probeId);
        assertThrows(IllegalStateException.class, () -> verifier.verify(dir));
        jdbc.update("DELETE FROM quarterly_observation WHERE probe_id=?", probeId);
        importer.importProbe(dir, UUID.randomUUID());
        Files.writeString(dir.resolve("sales-20251-1-1000.json"), "{}");
        assertThrows(IllegalStateException.class, () -> verifier.verify(dir));
    }

    @Test void missingPageRollsBackPriorInserts() throws Exception {
        Path dir = makeProbe();
        Files.delete(dir.resolve("stores-20252-1-1000.json"));
        var progress = new QuarterlyProbeImport.Progress();
        assertThrows(Exception.class, () -> importer.importProbe(dir, UUID.randomUUID(), progress));
        assertEquals(3, progress.pages);
        assertEquals(6, progress.readRows);
        assertEquals(6, progress.inserts);
        assertEquals(0, jdbc.queryForObject("SELECT count(*) FROM quarterly_observation WHERE probe_id=?", Integer.class, probeId));
        assertEquals(0, jdbc.queryForObject("SELECT count(*) FROM quarterly_import_run WHERE probe_id=?", Integer.class, probeId));
    }

    @Test void missingMetricIsNotConvertedToZero() throws Exception {
        Path dir = makeProbe();
        Path page = dir.resolve("sales-20252-1-1000.json");
        Files.writeString(page, Files.readString(page).replace("\"THSMON_SELNG_CO\":0.0", "\"THSMON_SELNG_CO\":null"));
        assertThrows(IllegalArgumentException.class, () -> importer.importProbe(dir, UUID.randomUUID()));
        assertEquals(0, jdbc.queryForObject("SELECT count(*) FROM quarterly_observation WHERE probe_id=?", Integer.class, probeId));
    }

    @Test void changedObservationDoesNotOverwritePreviousVersion() throws Exception {
        Path dir = makeProbe();
        importer.importProbe(dir, UUID.randomUUID());
        Path page = dir.resolve("sales-20252-1-1000.json");
        Files.writeString(page, Files.readString(page).replace("\"THSMON_SELNG_AMT\":100.0", "\"THSMON_SELNG_AMT\":101.0"));
        assertThrows(IllegalArgumentException.class, () -> importer.importProbe(dir, UUID.randomUUID()));
        assertEquals(8, jdbc.queryForObject("SELECT count(*) FROM quarterly_observation WHERE probe_id=?", Integer.class, probeId));
        String saved = jdbc.queryForObject("SELECT raw_json FROM quarterly_observation WHERE source='sales' AND quarter='20252' AND area_code='3110002' AND probe_id=?", String.class, probeId);
        assertTrue(saved.contains("100.0"));
    }

    @Test void failedConflictRecordsBothPageVersionsAfterRollback() throws Exception {
        Path dir = makeProbe();
        importer.importProbe(dir, UUID.randomUUID());
        Path page = dir.resolve("sales-20252-1-1000.json");
        Files.writeString(page, Files.readString(page).replace("\"THSMON_SELNG_AMT\":100.0", "\"THSMON_SELNG_AMT\":101.0"));
        UUID runId = UUID.randomUUID();
        runs.start(runId, "test", java.time.Instant.now());
        try {
            var progress = new QuarterlyProbeImport.Progress();
            assertThrows(IllegalArgumentException.class, () -> importer.importProbe(dir, runId, progress));
            assertTrue(runs.fail(runId, "invalid_data", java.time.Instant.now(), progress));
            assertEquals(1, jdbc.queryForObject("SELECT count(*) FROM quarterly_observation_conflict WHERE run_id=? AND existing_page_sha256<>incoming_page_sha256", Integer.class, runId));
            assertEquals(8, jdbc.queryForObject("SELECT count(*) FROM quarterly_observation WHERE probe_id=?", Integer.class, probeId));
        } finally {
            jdbc.update("DELETE FROM quarterly_observation_conflict WHERE run_id=?", runId);
            jdbc.update("DELETE FROM collection_run WHERE id=?", runId);
        }
    }

    @Test void inconsistentStoreTotalsFailAtomically() throws Exception {
        Path dir = makeProbe();
        Path page = dir.resolve("stores-20252-1-1000.json");
        Files.writeString(page, Files.readString(page).replace("\"FRC_STOR_CO\":1.0", "\"FRC_STOR_CO\":2.0"));
        assertThrows(IllegalArgumentException.class, () -> importer.importProbe(dir, UUID.randomUUID()));
        assertEquals(0, jdbc.queryForObject("SELECT count(*) FROM quarterly_observation WHERE probe_id=?", Integer.class, probeId));
    }

    @Test void completedPagesRequireConsistentCounts() throws Exception {
        Path dir = makeProbe();
        Path manifest = dir.resolve("run.json");
        Files.writeString(manifest, Files.readString(manifest).replace("\"status\":\"targets_found\"", "\"status\":\"targets_found\",\"complete_scan\":true,\"total\":2"));
        for (String source : new String[]{"sales", "stores"}) for (String quarter : new String[]{"20251", "20252"}) {
            Path page = dir.resolve(source + "-" + quarter + "-1-1000.json");
            Files.writeString(page, Files.readString(page).replace("\"RESULT\":", "\"list_total_count\":2,\"RESULT\":"));
        }
        var result = importer.importProbe(dir, UUID.randomUUID());
        assertTrue(result.pagesComplete());
        assertEquals(1, jdbc.queryForObject("SELECT count(*) FROM quarterly_import_run WHERE probe_id=? AND scan_status='pages_read'", Integer.class, probeId));
    }

    @Test void inaccurateCompleteScanIsRejected() throws Exception {
        Path dir = makeProbe();
        Path manifest = dir.resolve("run.json");
        Files.writeString(manifest, Files.readString(manifest).replace("\"status\":\"targets_found\"", "\"status\":\"targets_found\",\"complete_scan\":true,\"total\":3"));
        assertThrows(IllegalArgumentException.class, () -> importer.importProbe(dir, UUID.randomUUID()));
        assertEquals(0, jdbc.queryForObject("SELECT count(*) FROM quarterly_observation WHERE probe_id=?", Integer.class, probeId));
    }

    @Test void recordsKnownApiCallsAndRejectsInconsistentCounts() throws Exception {
        Path dir = makeProbe();
        Path manifest = dir.resolve("run.json");
        String original = Files.readString(manifest);
        Files.writeString(manifest, original.replace("\"page_size\":1000", "\"actual_calls\":4,\"retry_count\":0,\"page_size\":1000"));
        importer.importProbe(dir, UUID.randomUUID());
        assertEquals(4, jdbc.queryForObject("SELECT api_calls FROM quarterly_import_run WHERE probe_id=?", Integer.class, probeId));
        Files.writeString(manifest, original.replace("\"page_size\":1000", "\"actual_calls\":3,\"page_size\":1000"));
        assertThrows(IllegalArgumentException.class, () -> importer.importProbe(dir, UUID.randomUUID()));
        assertEquals(1, jdbc.queryForObject("SELECT count(*) FROM quarterly_import_run WHERE probe_id=?", Integer.class, probeId));
    }
}
