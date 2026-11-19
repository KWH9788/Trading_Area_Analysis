package kr.seoul.trading;

import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertEquals;

class PopulationStatusCommandTests {
    @Test void evaluatesProjectThresholdWithoutTreatingFutureAsCurrent() {
        assertEquals("future_time", PopulationStatus.freshness(-1));
        assertEquals("within_window", PopulationStatus.freshness(0));
        assertEquals("within_window", PopulationStatus.freshness(3600));
        assertEquals("stale", PopulationStatus.freshness(3601));
    }
}
