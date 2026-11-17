package kr.seoul.trading;

import java.nio.file.Path;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.stereotype.Component;

@Component
public class QuarterlyVerifyCommand implements ApplicationRunner {
    private final QuarterlyProbeVerify verifier;

    public QuarterlyVerifyCommand(QuarterlyProbeVerify verifier) {
        this.verifier = verifier;
    }

    @Override
    public void run(ApplicationArguments args) throws Exception {
        if (!args.containsOption("quarterly-verify-dir")) return;
        var values = args.getOptionValues("quarterly-verify-dir");
        if (values == null || values.size() != 1 || args.containsOption("quarterly-probe-dir") || args.containsOption("population-import-dir") || args.containsOption("population-status"))
            throw new IllegalArgumentException("Provide one verify directory without an import option");
        System.out.printf("Verified stored observations: %d%n", verifier.verify(Path.of(values.get(0))));
    }
}
