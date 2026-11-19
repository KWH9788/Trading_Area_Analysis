package kr.seoul.trading;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.test.context.ActiveProfiles;

import static org.junit.jupiter.api.Assertions.assertEquals;

@ActiveProfiles("dashboard")
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
        "spring.datasource.url=jdbc:postgresql://127.0.0.1:1/unavailable",
        "spring.datasource.username=unused",
        "spring.datasource.password=unused",
        "spring.datasource.driver-class-name=org.postgresql.Driver",
        "spring.datasource.hikari.initialization-fail-timeout=-1",
})
class DashboardDatabaseFailureTests {
    @LocalServerPort
    int port;

    @Test
    void unavailableDatabaseReturnsSanitizedErrorsWithinClientDeadline() throws Exception {
        try (var client = HttpClient.newHttpClient()) {
            for (String path : new String[]{
                    "/api/comparison?quarter=20254&industry=CS100010&area=3110002&area=3110003",
                    "/api/population?place=POI009",
            }) {
                var request = HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + path))
                        .timeout(Duration.ofSeconds(10)).GET().build();
                var response = client.send(request, HttpResponse.BodyHandlers.ofString());
                assertEquals(503, response.statusCode());
                assertEquals("{\"status\":\"database_unavailable\"}", response.body());
            }
        }
    }
}
