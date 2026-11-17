package kr.seoul.trading;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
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
class PopulationImportTests {
    @Autowired PopulationImport importer;
    @Autowired PopulationStatus status;
    @Autowired JdbcTemplate jdbc;
    @TempDir Path temp;
    private final String run = "20251111T120000Z-" + UUID.randomUUID().toString().substring(0, 8);
    @AfterEach void clean() {
        jdbc.update("DELETE FROM population_import_run WHERE source_run=?", run);
        jdbc.update("DELETE FROM population_observation WHERE first_source_run=?", run);
    }
    private Path fixture() throws Exception {
        Path dir = temp.resolve(run);
        Files.createDirectory(dir);
        Files.writeString(dir.resolve("run.json"), "{\"mode\":\"population_snapshot\",\"status\":\"success\",\"requested_area\":\"POI009\",\"collected_utc\":\"2025-01-01T04:00:00Z\"}");
        Files.writeString(dir.resolve("population.json"), "{\"RESULT\":{\"RESULT.CODE\":\"INFO-000\"},\"CITYDATA\":{\"AREA_CD\":\"POI009\",\"LIVE_PPLTN_STTS\":[{\"AREA_CD\":\"POI009\",\"PPLTN_TIME\":\"2025-01-01 12:40\",\"AREA_PPLTN_MIN\":\"0\",\"AREA_PPLTN_MAX\":\"100\"}]}}");
        return dir;
    }
    @Test void recordsSameObservationOnceAndNewTimeSeparately() throws Exception {
        Path dir = fixture();
        var first = importer.importRun(dir, UUID.randomUUID());
        assertEquals("inserted", first.outcome());
        assertEquals(Instant.parse("2025-01-01T03:40:00Z"), first.observedAt());
        assertEquals(Instant.parse("2025-01-01T04:00:00Z"), first.collectedAt());
        assertEquals("duplicate", importer.importRun(dir, UUID.randomUUID()).outcome());
        Path raw = dir.resolve("population.json");
        Files.writeString(raw, Files.readString(raw).replace("2025-01-01 12:40", "2025-01-01 12:45"));
        assertEquals("inserted", importer.importRun(dir, UUID.randomUUID()).outcome());
        assertEquals(2, jdbc.queryForObject("SELECT count(*) FROM population_observation WHERE first_source_run=?", Integer.class, run));
        assertEquals(3, jdbc.queryForObject("SELECT count(*) FROM population_import_run WHERE source_run=?", Integer.class, run));
    }
    @Test void conflictAndMissingValueNeverOverwriteOrBecomeZero() throws Exception {
        Path dir = fixture();
        importer.importRun(dir, UUID.randomUUID());
        Path raw = dir.resolve("population.json");
        String original = Files.readString(raw);
        Files.writeString(raw, original.replace("\"AREA_PPLTN_MAX\":\"100\"", "\"AREA_PPLTN_MAX\":\"101\""));
        assertThrows(IllegalArgumentException.class, () -> importer.importRun(dir, UUID.randomUUID()));
        Files.writeString(raw, original.replace("\"AREA_PPLTN_MAX\":\"100\"", "\"AREA_PPLTN_MAX\":null"));
        assertThrows(IllegalArgumentException.class, () -> importer.importRun(dir, UUID.randomUUID()));
        assertEquals(100, jdbc.queryForObject("SELECT population_max FROM population_observation WHERE first_source_run=?", Integer.class, run));
        assertEquals(1, jdbc.queryForObject("SELECT count(*) FROM population_import_run WHERE source_run=?", Integer.class, run));
    }
    @Test void rejectsUnexpectedAreaAndInvalidRange() throws Exception {
        Path dir = fixture();
        Path raw = dir.resolve("population.json");
        String original = Files.readString(raw);
        Files.writeString(raw, original.replace("POI009", "POI109"));
        assertThrows(IllegalArgumentException.class, () -> importer.importRun(dir, UUID.randomUUID()));
        Files.writeString(raw, original.replace("\"AREA_PPLTN_MIN\":\"0\"", "\"AREA_PPLTN_MIN\":\"101\""));
        assertThrows(IllegalArgumentException.class, () -> importer.importRun(dir, UUID.randomUUID()));
        assertEquals(0, jdbc.queryForObject("SELECT count(*) FROM population_observation WHERE first_source_run=?", Integer.class, run));
    }

    @Test void latestObservationAndLatestResponseAreDistinct() throws Exception {
        Path dir = fixture();
        importer.importRun(dir, UUID.randomUUID());
        Path manifest = dir.resolve("run.json");
        Files.writeString(manifest, Files.readString(manifest).replace("2025-01-01T04:00:00Z", "2025-01-01T05:00:00Z"));
        assertEquals("duplicate", importer.importRun(dir, UUID.randomUUID()).outcome());
        var result = status.read();
        assertEquals(Instant.parse("2025-01-01T03:40:00Z"), result.latestObservation().orElseThrow().observedAt());
        assertEquals(Instant.parse("2025-01-01T05:00:00Z"), result.latestImportedResponse().orElseThrow().collectedAt());
    }
}
