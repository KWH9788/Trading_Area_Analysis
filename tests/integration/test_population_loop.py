import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from run_population_loop import database_id, import_pending, local_lock


class PopulationLoopTests(unittest.TestCase):
    def test_failed_import_is_retried_and_success_is_marked_per_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run = root / "20250101T000000Z-abcdef12"
            run.mkdir()
            (run / "run.json").write_text(json.dumps({"mode": "population_snapshot", "status": "success"}), encoding="utf-8")
            calls = []
            def runner(command, **kwargs):
                calls.append(command)
                return types.SimpleNamespace(returncode=1 if len(calls) == 1 else 0)
            self.assertEqual(import_pending(root, "a" * 64, runner), 1)
            self.assertFalse((run / ("imported-" + "a" * 64 + ".json")).exists())
            self.assertEqual(import_pending(root, "a" * 64, runner), 0)
            self.assertEqual(import_pending(root, "a" * 64, runner), 0)
            self.assertEqual(len(calls), 2)
            self.assertEqual(import_pending(root, "b" * 64, runner), 0)
            self.assertEqual(len(calls), 3)

    def test_lock_is_exclusive_and_released_on_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / "loop.lock"
            with local_lock(lock):
                with self.assertRaises(OSError):
                    with local_lock(lock):
                        self.fail("duplicate loop acquired lock")
            with local_lock(lock):
                pass

    def test_requires_explicit_postgresql_configuration(self):
        with self.assertRaises(ValueError):
            database_id({})
        env = {"SPRING_DATASOURCE_URL": "jdbc:postgresql://localhost:55432/trading",
               "SPRING_DATASOURCE_USERNAME": "trading", "SPRING_DATASOURCE_PASSWORD": "secret"}
        self.assertNotIn("secret", database_id(env))


if __name__ == "__main__":
    unittest.main()
