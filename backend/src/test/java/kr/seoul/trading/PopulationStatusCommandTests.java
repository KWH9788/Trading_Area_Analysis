package kr.seoul.trading;

import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertEquals;

class PopulationStatusCommandTests {
    @Test void evaluatesProjectThresholdWithoutTreatingFutureAsCurrent() {
        assertEquals("future_time", PopulationStatusCommand.freshness(-1));
        assertEquals("within_window", PopulationStatusCommand.freshness(0));
        assertEquals("within_window", PopulationStatusCommand.freshness(3600));
        assertEquals("stale", PopulationStatusCommand.freshness(3601));
    }
}
