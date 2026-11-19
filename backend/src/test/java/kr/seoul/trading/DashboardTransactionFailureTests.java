package kr.seoul.trading;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.sql.SQLException;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.transaction.TransactionSystemException;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.when;

@ActiveProfiles("dashboard")
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class DashboardTransactionFailureTests {
    @LocalServerPort
    int port;
    @MockitoBean
    QuarterlyComparison comparison;
    @MockitoBean
    PopulationStatus population;

    @Test
    void brokenConnectionDuringRollbackReturnsSanitizedDatabaseError() throws Exception {
        var failure = new TransactionSystemException("private connection details", new SQLException("Connection is closed"));
        when(comparison.read(anyString(), anyString(), anyList())).thenThrow(failure);
        when(population.read(anyString())).thenThrow(failure);
        try (var client = HttpClient.newHttpClient()) {
            for (String path : new String[]{
                    "/api/comparison?quarter=20254&industry=CS100010&area=3110002&area=3110003",
                    "/api/population?place=POI009",
            }) {
                var response = client.send(HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + path))
                        .GET().build(), HttpResponse.BodyHandlers.ofString());
                assertEquals(503, response.statusCode());
                assertEquals("{\"status\":\"database_unavailable\"}", response.body());
            }
        }
    }
}
