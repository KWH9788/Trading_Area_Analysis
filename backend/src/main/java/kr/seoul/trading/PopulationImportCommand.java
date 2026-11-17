package kr.seoul.trading;

import java.nio.file.Path;
import java.time.Instant;
import java.util.UUID;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.stereotype.Component;

@Component
public class PopulationImportCommand implements ApplicationRunner {
    private final PopulationImport importer;
    private final CollectionRuns runs;
    public PopulationImportCommand(PopulationImport importer, CollectionRuns runs) {
        this.importer = importer;
        this.runs = runs;
    }
    @Override
    public void run(ApplicationArguments args) throws Exception {
        if (!args.containsOption("population-import-dir")) return;
        var values = args.getOptionValues("population-import-dir");
        if (values == null || values.size() != 1 || args.containsOption("quarterly-probe-dir") || args.containsOption("quarterly-verify-dir") || args.containsOption("population-status"))
            throw new IllegalArgumentException("Provide only one import or verify option");
        UUID id = UUID.randomUUID();
        runs.start(id, "population_import", Instant.now());
        try {
            var result = importer.importRun(Path.of(values.get(0)), id);
            if (!runs.finish(id, "success", Instant.now())) throw new IllegalStateException("Unable to finish import run");
            System.out.printf("Population import: run=%s outcome=%s observed_utc=%s range=%d-%d collected_utc=%s time_basis=%s%n",
                    id, result.outcome(), result.observedAt(), result.min(), result.max(), result.collectedAt(), result.timeBasis());
        } catch (Exception ex) {
            String reason = ex instanceof java.io.IOException ? "input_unavailable"
                    : ex instanceof IllegalArgumentException ? "invalid_data"
                    : ex instanceof org.springframework.dao.DataAccessException ? "database_error" : "unexpected_error";
            try { if (!runs.fail(id, reason, Instant.now())) ex.addSuppressed(new IllegalStateException("Unable to record failure")); }
            catch (Exception failure) { ex.addSuppressed(failure); }
            throw ex;
        }
    }
}
