package kr.seoul.trading;

import java.nio.file.Path;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.stereotype.Component;

@Component
public class QuarterlyImportCommand implements ApplicationRunner {
    private final QuarterlyProbeImport importer;

    public QuarterlyImportCommand(QuarterlyProbeImport importer) {
        this.importer = importer;
    }

    @Override
    public void run(ApplicationArguments args) throws Exception {
        if (!args.containsOption("quarterly-probe-dir")) return;
        var values = args.getOptionValues("quarterly-probe-dir");
        if (values == null || values.size() != 1) throw new IllegalArgumentException("Provide one probe directory");
        var result = importer.importProbe(Path.of(values.get(0)));
        System.out.printf("Partial probe import: pages=%d read=%d inserted=%d duplicates=%d outside_selection=%d%n",
                result.pages(), result.readRows(), result.inserted(), result.duplicates(), result.outsideSelection());
    }
}
