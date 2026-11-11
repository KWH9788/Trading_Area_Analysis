package kr.seoul.trading;

import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.jdbc.core.JdbcTemplate;

import static org.junit.jupiter.api.Assertions.assertEquals;

@SpringBootTest
class BackendApplicationTests {
	@Autowired
	JdbcTemplate jdbc;

	@Test
	void contextLoadsAndCanQueryDatabase() {
		assertEquals(1, jdbc.queryForObject("SELECT 1", Integer.class));
	}

}
