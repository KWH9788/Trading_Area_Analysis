package kr.seoul.trading;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.sql.Timestamp;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.UUID;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.jdbc.Sql;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

@ActiveProfiles("dashboard")
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
        properties = "trading.boundaries-file=missing-test-boundaries.geojson")
@Sql(scripts = "/schema.sql")
class DashboardApiTests {
    private static final String COMPARISON = "/api/comparison?quarter=20991&industry=ZZ999999";

    @LocalServerPort
    int port;
    @Autowired
    JdbcTemplate jdbc;
    @Autowired
    JsonMapper mapper;

    @AfterEach
    void deleteFixtures() {
        jdbc.update("DELETE FROM quarterly_observation WHERE quarter='20991' AND industry_code='ZZ999999' AND raw_file='fixture'");
        jdbc.update("DELETE FROM population_import_run WHERE area_code='POI997' AND source_run='fixture'");
        jdbc.update("DELETE FROM population_observation WHERE area_code='POI997' AND first_source_run='fixture'");
    }

    @Test
    void quarterlyComparisonUsesFiltersAndSeparatesZeroFromMissing() throws Exception {
        insertQuarter("sales", "3999997", "{\"THSMON_SELNG_AMT\":0,\"THSMON_SELNG_CO\":9}", QuarterlyComparison.INPUT_VERSION);
        insertQuarter("stores", "3999997", "{\"SIMILR_INDUTY_STOR_CO\":5,\"STOR_CO\":3,\"FRC_STOR_CO\":2}", QuarterlyComparison.INPUT_VERSION);
        insertQuarter("sales", "3999998", "{\"THSMON_SELNG_AMT\":99}", QuarterlyComparison.INPUT_VERSION);
        insertQuarter("stores", "3999998", "{\"SIMILR_INDUTY_STOR_CO\":18}", "older-probe");

        var single = json(COMPARISON + "&area=3999997", 200);
        assertEquals("ok", single.path("status").asText());
        var both = json(COMPARISON + "&area=3999998&area=3999997", 200);
        assertEquals("partial", both.path("status").asText());
        var candidates = both.path("candidates");
        assertEquals("3999998", candidates.get(0).path("areaCode").asText());
        assertEquals("partial", candidates.get(0).path("salesStatus").asText());
        assertTrue(candidates.get(0).path("sales").path("transactions").isNull());
        assertTrue(candidates.get(0).path("stores").isNull());
        assertEquals(0, candidates.get(1).path("sales").path("amountWon").asLong());
        assertEquals(5, candidates.get(1).path("stores").path("total").asLong());
        assertEquals("missing", json(COMPARISON + "&area=3999996", 200).path("status").asText());
        assertEquals("invalid_filter", json(COMPARISON + "&area=3999997&area=3999997", 400).path("status").asText());
        assertEquals("invalid_filter", json("/api/comparison?quarter=20991&industry=ZZ999999", 400).path("status").asText());
    }

    @Test
    void populationReturnsObservedAndCollectedTimesAndFreshnessByPlace() throws Exception {
        var now = Instant.now().truncatedTo(ChronoUnit.SECONDS);
        var old = now.minusSeconds(7200);
        insertPopulation(old, now.minusSeconds(7000));
        var stale = json("/api/population?place=POI997", 200);
        assertEquals("stale", stale.path("status").asText());
        assertEquals(old.toString(), stale.path("observation").path("observedAt").asText());
        assertEquals(now.minusSeconds(7000).toString(), stale.path("latestImportedResponse").path("collectedAt").asText());
        insertPopulation(now.minusSeconds(30), now);
        assertEquals("within_window", json("/api/population?place=POI997", 200).path("status").asText());
        insertPopulation(now.plusSeconds(60), now.plusSeconds(120));
        assertEquals("future_time", json("/api/population?place=POI997", 200).path("status").asText());
        assertEquals("missing", json("/api/population?place=POI998", 200).path("status").asText());
        assertEquals("invalid_filter", json("/api/population?place=unknown", 400).path("status").asText());
    }

    @Test
    void servesDashboardAndHandlesMissingMapIndependently() throws Exception {
        var dashboard = get("/");
        assertEquals(200, dashboard.statusCode());
        assertTrue(dashboard.body().contains("후보 상권 비교"));
        assertEquals(200, get("/dashboard.js").statusCode());
        assertEquals(404, get("/api/boundaries").statusCode());
    }

    @Test
    void storeDirectoryReadsLatestCompleteSnapshotAndReportsFailedAttempt() throws Exception {
        UUID previous = UUID.randomUUID(), latest = UUID.randomUUID(), failed = UUID.randomUUID();
        String endpoint = "/api/stores?area=3110002";
        try {
            assertEquals("missing", json(endpoint, 200).path("status").asText());
            insertStoreRun(previous, "success", Instant.parse("2026-06-01T01:00:00Z"), null);
            insertStoreRun(latest, "success", Instant.parse("2026-06-01T02:00:00Z"), null);
            insertStoreRun(failed, "failed", Instant.parse("2026-06-01T03:00:00Z"), "interrupted");
            jdbc.update("""
                    INSERT INTO store_snapshot
                    (area_code, run_id, collected_at, reference_month, boundary_sha256,
                     source_count, unmapped_count, outside_count, store_count)
                    VALUES ('3110002', ?, CURRENT_TIMESTAMP, '202605', ?, 3, 1, 1, 1)
                    """, latest, "1".repeat(64));
            jdbc.update("""
                    INSERT INTO store_listing (area_code, business_id, run_id, name, longitude, latitude)
                    VALUES ('3110002', 'fixture-old', ?, 'Old listing', 126.95, 37.57),
                           ('3110002', 'fixture-current', ?, 'Current listing', 126.95, 37.57)
                    """, previous, latest);
            var result = json(endpoint, 200);
            assertEquals("partial", result.path("status").asText());
            assertEquals(1, result.path("snapshot").path("unmappedCount").asInt());
            assertEquals("202605", result.path("snapshot").path("referenceMonth").asText());
            assertEquals("failed", result.path("latestAttempt").path("status").asText());
            assertEquals("interrupted", result.path("latestAttempt").path("failureReason").asText());
            assertEquals(1, result.path("stores").size());
            assertEquals("fixture-current", result.path("stores").get(0).path("businessId").asText());
            assertEquals("invalid_filter", json("/api/stores?area=9999999", 400).path("status").asText());
        } finally {
            jdbc.update("DELETE FROM store_listing WHERE run_id IN (?,?)", previous, latest);
            jdbc.update("DELETE FROM store_snapshot WHERE run_id=?", latest);
            jdbc.update("DELETE FROM collection_run WHERE id IN (?,?,?)", previous, latest, failed);
        }
    }

    private void insertStoreRun(UUID id, String status, Instant at, String failure) {
        jdbc.update("""
                INSERT INTO collection_run (id, source, started_at, status, failure_reason)
                VALUES (?, 'semas_store:3110002', ?, ?, ?)
                """, id, Timestamp.from(at), status, failure);
    }

    private JsonNode json(String path, int status) throws Exception {
        var response = get(path);
        assertEquals(status, response.statusCode(), response.body());
        return mapper.readTree(response.body());
    }

    private HttpResponse<String> get(String path) throws Exception {
        var request = HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + path)).GET().build();
        try (var client = HttpClient.newHttpClient()) {
            return client.send(request, HttpResponse.BodyHandlers.ofString());
        }
    }

    private void insertQuarter(String source, String area, String raw, String version) {
        jdbc.update("""
                INSERT INTO quarterly_observation
                (source, quarter, area_code, industry_code, raw_json, raw_file, raw_sha256, probe_id, collected_at)
                VALUES (?, '20991', ?, 'ZZ999999', ?, 'fixture', ?, ?, CURRENT_TIMESTAMP)
                """, source, area, raw, "0".repeat(64), version);
    }

    private void insertPopulation(Instant observed, Instant collected) {
        jdbc.update("""
                INSERT INTO population_observation
                (area_code, observed_at, population_min, population_max, first_collected_at, first_source_run)
                VALUES ('POI997', ?, 10, 20, ?, 'fixture')
                """, Timestamp.from(observed), Timestamp.from(collected));
        jdbc.update("""
                INSERT INTO population_import_run
                (id, source_run, source_kind, area_code, observed_at, collected_at, collected_time_basis, raw_sha256, outcome)
                VALUES (?, 'fixture', 'fixture', 'POI997', ?, ?, 'response_received', ?, 'inserted')
                """, UUID.randomUUID(), Timestamp.from(observed), Timestamp.from(collected), "0".repeat(64));
    }
}
