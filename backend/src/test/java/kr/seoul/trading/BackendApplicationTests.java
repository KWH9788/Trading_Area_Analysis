package kr.seoul.trading;

import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.jdbc.Sql;
import org.springframework.transaction.annotation.Transactional;
import java.time.Instant;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import org.springframework.dao.DataIntegrityViolationException;

@SpringBootTest
@Sql(scripts = "/schema.sql")
@Transactional
class BackendApplicationTests {
	@Autowired
	JdbcTemplate jdbc;
	@Autowired
	CollectionRuns runs;

	@Test
	void contextLoadsAndCanQueryDatabase() {
		assertEquals(1, jdbc.queryForObject("SELECT 1", Integer.class));
	}

	@Test
	void recordsAndFinishesRunOnce() {
		UUID id = UUID.randomUUID();
		Instant start = Instant.parse("2025-01-01T00:00:00Z");
		runs.start(id, "synthetic", start);
		assertThrows(IllegalArgumentException.class, () -> runs.finish(id, "running", start));
		assertTrue(runs.finish(id, "partial", start.plusSeconds(3)));
		assertFalse(runs.finish(id, "success", start.plusSeconds(4)));
		assertFalse(runs.finish(UUID.randomUUID(), "failed", start.plusSeconds(4)));
		assertEquals("partial", jdbc.queryForObject("SELECT status FROM collection_run WHERE id = ?", String.class, id));
		assertThrows(DataIntegrityViolationException.class, () -> runs.start(id, "synthetic", start));
	}

	@Test
	void recordsSanitizedFailureCategory() {
		UUID id = UUID.randomUUID();
		Instant start = Instant.parse("2025-01-01T00:00:00Z");
		runs.start(id, "synthetic", start);
		assertThrows(IllegalArgumentException.class, () -> runs.fail(id, "untrusted details", start));
		assertTrue(runs.fail(id, "input_unavailable", start.plusSeconds(1)));
		assertEquals("input_unavailable", jdbc.queryForObject("SELECT failure_reason FROM collection_run WHERE id=?", String.class, id));
		assertFalse(runs.fail(id, "database_error", start.plusSeconds(2)));
	}

}
