package kr.seoul.trading;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import java.util.HashSet;
import java.util.List;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Profile;
import org.springframework.core.io.FileSystemResource;
import org.springframework.core.io.Resource;
import org.springframework.dao.DataAccessException;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.transaction.TransactionException;
import org.springframework.web.bind.MissingRequestValueException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import tools.jackson.core.JacksonException;

@RestController
@Profile("dashboard")
@RequestMapping("/api")
public class DashboardApi {
    private final QuarterlyComparison comparison;
    private final PopulationStatus population;
    private final StoreDirectory storeDirectory;
    private final Path boundaryFile;

    public DashboardApi(QuarterlyComparison comparison, PopulationStatus population, StoreDirectory storeDirectory,
                        @Value("${trading.boundaries-file}") String boundaryFile) {
        this.comparison = comparison;
        this.population = population;
        this.storeDirectory = storeDirectory;
        this.boundaryFile = Path.of(boundaryFile);
    }

    @GetMapping("/comparison")
    public QuarterlyComparison.Result comparison(@RequestParam("quarter") String quarter,
                                                @RequestParam("industry") String industry,
                                                @RequestParam("area") List<String> areas) {
        if (!quarter.matches("[0-9]{4}[1-4]") || !industry.matches("[A-Z]{2}[0-9]{6}")
                || areas.isEmpty() || areas.size() > 2 || new HashSet<>(areas).size() != areas.size()
                || areas.stream().anyMatch(area -> !area.matches("[0-9]{7}"))) {
            throw new IllegalArgumentException("Invalid comparison filter");
        }
        return comparison.read(quarter, industry, areas);
    }

    @GetMapping("/population")
    public PopulationResult population(@RequestParam("place") String place) {
        if (!place.matches("POI[0-9]{3}")) throw new IllegalArgumentException("Invalid place code");
        var result = population.read(place);
        var observation = result.latestObservation().orElse(null);
        var latestResponse = result.latestImportedResponse().orElse(null);
        Long age = observation == null ? null : Duration.between(observation.observedAt(), Instant.now()).getSeconds();
        String status = age == null ? "missing" : PopulationStatus.freshness(age);
        return new PopulationResult(place, status, age, PopulationStatus.MAX_AGE_SECONDS, observation, latestResponse);
    }

    @GetMapping("/stores")
    public StoreDirectory.Result stores(@RequestParam("area") String area) {
        if (!area.equals("3110002") && !area.equals("3110003")) {
            throw new IllegalArgumentException("Invalid store area");
        }
        return storeDirectory.read(area);
    }

    @GetMapping("/boundaries")
    public ResponseEntity<Resource> boundaries() {
        if (!Files.isRegularFile(boundaryFile) || !Files.isReadable(boundaryFile)) {
            return ResponseEntity.notFound().build();
        }
        return ResponseEntity.ok().contentType(MediaType.parseMediaType("application/geo+json"))
                .body(new FileSystemResource(boundaryFile));
    }

    @ExceptionHandler({IllegalArgumentException.class, MissingRequestValueException.class})
    public ResponseEntity<ApiError> invalidRequest() {
        return ResponseEntity.badRequest().body(new ApiError("invalid_filter"));
    }

    @ExceptionHandler({DataAccessException.class, TransactionException.class})
    public ResponseEntity<ApiError> databaseError() {
        return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE).body(new ApiError("database_unavailable"));
    }

    @ExceptionHandler(JacksonException.class)
    public ResponseEntity<ApiError> invalidStoredData() {
        return ResponseEntity.internalServerError().body(new ApiError("stored_data_error"));
    }

    public record PopulationResult(String placeCode, String status, Long ageSeconds, long maxAgeSeconds,
                                   PopulationStatus.Observation observation,
                                   PopulationStatus.Response latestImportedResponse) {}
    public record ApiError(String status) {}
}
