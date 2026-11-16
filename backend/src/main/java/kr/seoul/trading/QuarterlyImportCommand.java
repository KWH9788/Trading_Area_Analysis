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
        if (values == null || values.size() != 1) throw new IllegalArgumentException("Provide one probe directory");
        UUID runId = UUID.randomUUID();
        runs.start(runId, "quarterly_probe_import", Instant.now());
        try {
            var result = importer.importProbe(Path.of(values.get(0)), runId);
            if (!runs.finish(runId, "partial", Instant.now())) throw new IllegalStateException("Unable to finish import run");
            System.out.printf("Partial probe import: run=%s pages=%d read=%d inserted=%d duplicates=%d outside_selection=%d%n",
                    runId, result.pages(), result.readRows(), result.inserted(), result.duplicates(), result.outsideSelection());
        } catch (Exception ex) {
            try { runs.finish(runId, "failed", Instant.now()); }
            catch (Exception recordFailure) { ex.addSuppressed(recordFailure); }
            throw ex;
        }
    }
}
