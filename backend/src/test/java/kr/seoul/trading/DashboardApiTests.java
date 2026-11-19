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
