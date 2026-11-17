package kr.seoul.trading;

import java.time.Duration;
import java.time.Instant;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.stereotype.Component;

@Component
public class PopulationStatusCommand implements ApplicationRunner {
    static final long MAX_AGE_SECONDS = 3600;
    private final PopulationStatus status;
    public PopulationStatusCommand(PopulationStatus status) { this.status = status; }

    @Override
    public void run(ApplicationArguments args) {
        if (!args.containsOption("population-status")) return;
        var values = args.getOptionValues("population-status");
        if ((values != null && !values.isEmpty()) || args.containsOption("population-import-dir")
                || args.containsOption("quarterly-probe-dir") || args.containsOption("quarterly-verify-dir"))
            throw new IllegalArgumentException("Provide only one population status or import option");
        var result = status.read();
        if (result.latestObservation().isEmpty()) {
            System.out.println("Population status: no observations");
        } else {
            var obs = result.latestObservation().get();
            long age = Duration.between(obs.observedAt(), Instant.now()).getSeconds();
            System.out.printf("Population status: area=POI009 observed_utc=%s range=%d-%d age_seconds=%d freshness=%s max_age_seconds=%d policy=project_provisional%n",
                    obs.observedAt(), obs.min(), obs.max(), age, freshness(age), MAX_AGE_SECONDS);
        }
        if (result.latestImportedResponse().isEmpty()) {
            System.out.println("Latest imported response: none");
        } else {
            var response = result.latestImportedResponse().get();
            System.out.printf("Latest imported response: collected_utc=%s time_basis=%s%n", response.collectedAt(), response.timeBasis());
        }
    }

    static String freshness(long ageSeconds) {
        if (ageSeconds < 0) return "future_time";
        return ageSeconds <= MAX_AGE_SECONDS ? "within_window" : "stale";
    }
}
