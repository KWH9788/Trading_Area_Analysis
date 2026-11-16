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

class QuarterlyImportCommandTests {
    @Test void recordsFailureWhenInputIsMissing() throws Exception {
        var importer = mock(QuarterlyProbeImport.class);
        var runs = mock(CollectionRuns.class);
        when(importer.importProbe(any(Path.class), any(UUID.class), any())).thenThrow(new IOException("missing"));
        var command = new QuarterlyImportCommand(importer, runs);
        assertThrows(IOException.class, () -> command.run(new DefaultApplicationArguments("--quarterly-probe-dir=missing")));
        verify(runs).start(any(UUID.class), eq("quarterly_probe_import"), any(Instant.class));
        verify(runs).fail(any(UUID.class), eq("input_unavailable"), any(Instant.class), any());
    }

    @Test void recordsPartialWhenProbeWasImported() throws Exception {
        var importer = mock(QuarterlyProbeImport.class);
        var runs = mock(CollectionRuns.class);
        when(importer.importProbe(any(Path.class), any(UUID.class), any())).thenReturn(new QuarterlyProbeImport.Result(1, 2, 2, 0, 0, false));
        when(runs.finish(any(UUID.class), eq("partial"), any(Instant.class))).thenReturn(true);
        var command = new QuarterlyImportCommand(importer, runs);
        command.run(new DefaultApplicationArguments("--quarterly-probe-dir=probe"));
        verify(runs).finish(any(UUID.class), eq("partial"), any(Instant.class));
        verify(runs, never()).finish(any(UUID.class), eq("success"), any(Instant.class));
    }

    @Test void recordsSuccessForPagesRead() throws Exception {
        var importer = mock(QuarterlyProbeImport.class);
        var runs = mock(CollectionRuns.class);
        when(importer.importProbe(any(Path.class), any(UUID.class), any())).thenReturn(new QuarterlyProbeImport.Result(4, 8, 8, 0, 0, true));
        when(runs.finish(any(UUID.class), eq("success"), any(Instant.class))).thenReturn(true);
        new QuarterlyImportCommand(importer, runs).run(new DefaultApplicationArguments("--quarterly-probe-dir=probe"));
        verify(runs).finish(any(UUID.class), eq("success"), any(Instant.class));
    }

    @Test void rejectsImportAndVerificationTogetherBeforeWriting() {
        var importer = mock(QuarterlyProbeImport.class);
        var runs = mock(CollectionRuns.class);
        var command = new QuarterlyImportCommand(importer, runs);
        assertThrows(IllegalArgumentException.class, () -> command.run(new DefaultApplicationArguments(
                "--quarterly-probe-dir=probe", "--quarterly-verify-dir=probe")));
        verifyNoInteractions(importer, runs);
    }
}
