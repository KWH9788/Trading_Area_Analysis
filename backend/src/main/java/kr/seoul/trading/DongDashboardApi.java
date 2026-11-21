package kr.seoul.trading;

import java.nio.file.Files;
import java.nio.file.Path;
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
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;

@RestController
@Profile("dashboard")
@RequestMapping("/api/dongs")
public class DongDashboardApi {
    private final DongPopulation population;
    private final DongIndustry industry;
    private final Path boundaries;

    public DongDashboardApi(DongPopulation population, DongIndustry industry,
                           @Value("${trading.dong-boundaries-file}") String boundaries) {
        this.population = population;
        this.industry = industry;
        this.boundaries = Path.of(boundaries);
    }

    @GetMapping("/catalog")
    public DongIndustry.Catalog catalog() {
        return industry.catalog();
    }

    @GetMapping("/population")
    public DongPopulation.Result population(@RequestParam("age") List<Integer> ages,
            @RequestParam("sex") String sex, @RequestParam("weekday") List<Integer> days,
            @RequestParam("start") int start, @RequestParam("end") int end) {
        return population.read(ages, sex, days, start, end);
    }

    @GetMapping("/industry")
    public List<DongIndustry.Metrics> industry(@RequestParam("quarter") String quarter,
                                                @RequestParam("industry") String industryCode) {
        return industry.read(quarter, industryCode);
    }

    @GetMapping("/industry-detail")
    public DongIndustry.Detail industryDetail(@RequestParam("industry") String industryCode,
            @RequestParam(value = "quarter", required = false) String quarter) {
        return industry.detail(industryCode, quarter);
    }

    @GetMapping("/boundaries")
    public ResponseEntity<Resource> boundaries() {
        if (!Files.isRegularFile(boundaries) || !Files.isReadable(boundaries)) {
            return ResponseEntity.notFound().build();
        }
        return ResponseEntity.ok().contentType(MediaType.parseMediaType("application/geo+json"))
                .body(new FileSystemResource(boundaries));
    }

    @ExceptionHandler({IllegalArgumentException.class, MissingRequestValueException.class,
            MethodArgumentTypeMismatchException.class})
    public ResponseEntity<DashboardApi.ApiError> invalidFilter() {
        return ResponseEntity.badRequest().body(new DashboardApi.ApiError("invalid_filter"));
    }

    @ExceptionHandler({DataAccessException.class, TransactionException.class})
    public ResponseEntity<DashboardApi.ApiError> databaseError() {
        return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE)
                .body(new DashboardApi.ApiError("database_unavailable"));
    }
}
