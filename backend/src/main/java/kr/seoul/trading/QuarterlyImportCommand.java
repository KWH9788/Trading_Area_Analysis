package kr.seoul.trading;

import java.nio.file.Path;
import java.time.Instant;
import java.util.UUID;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.stereotype.Component;

@Component
public class QuarterlyImportCommand implements ApplicationRunner {
    private final QuarterlyProbeImport importer;
    private final CollectionRuns runs;

    public QuarterlyImportCommand(QuarterlyProbeImport importer, CollectionRuns runs) {
        this.importer = importer;
        this.runs = runs;
    }

    @Override
    public void run(ApplicationArguments args) throws Exception {
        if (!args.containsOption("quarterly-probe-dir")) return;
        var values = args.getOptionValues("quarterly-probe-dir");
        if (values == null || values.size() != 1 || args.containsOption("quarterly-verify-dir") || args.containsOption("population-import-dir") || args.containsOption("population-status"))
            throw new IllegalArgumentException("Provide one probe directory without a verify option");
        UUID runId = UUID.randomUUID();
        var progress = new QuarterlyProbeImport.Progress();
        runs.start(runId, "quarterly_probe_import", Instant.now());
        try {
            var result = importer.importProbe(Path.of(values.get(0)), runId, progress);
            String status = result.pagesComplete() ? "success" : "partial";
            if (!runs.finish(runId, status, Instant.now())) throw new IllegalStateException("Unable to finish import run");
            System.out.printf("Probe import: run=%s status=%s pages=%d read=%d inserted=%d duplicates=%d outside_selection=%d%n",
                    runId, status, result.pages(), result.readRows(), result.inserted(), result.duplicates(), result.outsideSelection());
        } catch (Exception ex) {
            String reason = ex instanceof java.io.IOException ? "input_unavailable"
                    : ex instanceof IllegalArgumentException ? "invalid_data"
                    : ex instanceof org.springframework.dao.DataAccessException ? "database_error" : "unexpected_error";
            try {
                if (!runs.fail(runId, reason, Instant.now(), progress))
                    ex.addSuppressed(new IllegalStateException("Unable to record failed run"));
            }
            catch (Exception recordFailure) { ex.addSuppressed(recordFailure); }
            throw ex;
        }
    }
}
