package kr.seoul.trading;

import java.io.IOException;
import java.nio.file.Path;
import java.time.Instant;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.boot.DefaultApplicationArguments;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

class PopulationImportCommandTests {
    @Test void failedInputRecordsFailure() throws Exception {
        var importer = mock(PopulationImport.class);
        var runs = mock(CollectionRuns.class);
        when(importer.importRun(any(Path.class), any(UUID.class))).thenThrow(new IOException());
        assertThrows(IOException.class, () -> new PopulationImportCommand(importer, runs)
                .run(new DefaultApplicationArguments("--population-import-dir=missing")));
        verify(runs).fail(any(UUID.class), eq("input_unavailable"), any(Instant.class));
    }

    @Test void conflictingCommandsDoNotStartImport() {
        var importer = mock(PopulationImport.class);
        var runs = mock(CollectionRuns.class);
        assertThrows(IllegalArgumentException.class, () -> new PopulationImportCommand(importer, runs)
                .run(new DefaultApplicationArguments("--population-import-dir=one", "--quarterly-probe-dir=two")));
        verifyNoInteractions(importer, runs);
    }
}
