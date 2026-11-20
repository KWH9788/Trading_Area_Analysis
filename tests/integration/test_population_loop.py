import hashlib
from datetime import datetime, timedelta, timezone
import json
import os
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from run_population_loop import (CollectorAlreadyRunning, database_config, database_lock, hourly_window,
                                 import_pending, run_cycle, run_hourly_cycle, wait_seconds)
import run_population_loop


class Cursor:
    def __init__(self, rows): self.rows = rows
    def fetchone(self): return self.rows[0] if self.rows else None
    def fetchall(self): return self.rows


class FakeDatabase:
    def __init__(self, lock=True, remaining=None):
        self.rows = {}
        self.lock = lock
        self.remaining = remaining
        self.closed = False
    def execute(self, sql, params=()):
        if self.closed: raise ConnectionError("lost database session")
        if sql == "SELECT 1": return Cursor([(1,)])
        if "pg_try_advisory_lock" in sql: return Cursor([(self.lock,)])
        if "EXTRACT(EPOCH" in sql: return Cursor([(self.remaining,)])
        if "SELECT r.raw_sha256" in sql: return Cursor(self.rows.get(params[0], []))
        raise AssertionError("unexpected SQL")
    def close(self): self.closed = True


class PopulationLoopTests(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "POSIX Gradle wrapper invocation")
    def test_nonexecutable_gradle_wrapper_imports_saved_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            backend = root / "backend"
            backend.mkdir()
            wrapper = backend / "gradlew"
            wrapper.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > invoked.txt\n', encoding="utf-8")
            wrapper.chmod(0o644)
            output = root / "snapshots"
            run = output / "20250101T000000Z-abcdef12"
            run.mkdir(parents=True)
            (run / "run.json").write_text(json.dumps({"mode": "population_snapshot", "status": "success"}), encoding="utf-8")
            (run / "population.json").write_bytes(b"saved snapshot")
            with patch.object(run_population_loop, "ROOT", root):
                self.assertEqual(import_pending(output, FakeDatabase()), 0)
            self.assertEqual((backend / "invoked.txt").read_text().splitlines(), [
                "bootRun", "--args=--population-import-dir=../data/raw/seoul-population-snapshots/" + run.name,
            ])

    def test_failed_import_is_retried_using_database_not_local_markers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run = root / "20250101T000000Z-abcdef12"
            run.mkdir()
            (run / "run.json").write_text(json.dumps({"mode": "population_snapshot", "status": "success"}), encoding="utf-8")
            (run / "population.json").write_bytes(b"original")
            (run / "imported-old.json").write_text("{}", encoding="utf-8")
            db = FakeDatabase()
            calls = []
            def runner(command, **kwargs):
                calls.append(command)
                if len(calls) > 1:
                    db.rows[run.name] = [(hashlib.sha256(b"original").hexdigest(), True)]
                return types.SimpleNamespace(returncode=1 if len(calls) == 1 else 0)
            self.assertEqual(import_pending(root, db, runner), 1)
            self.assertEqual(import_pending(root, db, runner), 0)
            self.assertEqual(import_pending(root, db, runner), 0)
            self.assertEqual(len(calls), 2)
            db.rows[run.name] = [(hashlib.sha256(b"original").hexdigest(), False)]
            self.assertEqual(import_pending(root, db, runner), 0)
            self.assertEqual(len(calls), 3)
            (run / "population.json").write_bytes(b"changed")
            self.assertEqual(import_pending(root, db, runner), 1)
            self.assertEqual(len(calls), 3)

    def test_lock_is_released_and_refuses_second_collector(self):
        env = {"SPRING_DATASOURCE_URL": "jdbc:postgresql://localhost/db", "SPRING_DATASOURCE_USERNAME": "user", "SPRING_DATASOURCE_PASSWORD": "secret"}
        good = FakeDatabase()
        with database_lock(env, lambda *a, **kw: good) as connection:
            self.assertIs(connection, good)
        self.assertTrue(good.closed)
        denied = FakeDatabase(lock=False)
        with self.assertRaises(CollectorAlreadyRunning):
            with database_lock(env, lambda *a, **kw: denied): pass
        self.assertTrue(denied.closed)

    def test_resume_wait_and_future_clock_guard(self):
        self.assertEqual(wait_seconds(FakeDatabase(remaining=None)), 0)
        self.assertEqual(wait_seconds(FakeDatabase(remaining=200.2)), 201)
        self.assertEqual(wait_seconds(FakeDatabase(remaining=-20)), 0)
        with self.assertRaises(ValueError): wait_seconds(FakeDatabase(remaining=1000))

    def test_requires_explicit_postgresql_configuration(self):
        with self.assertRaises(ValueError): database_config({})
        env = {"SPRING_DATASOURCE_URL": "jdbc:postgresql://localhost:55432/trading",
               "SPRING_DATASOURCE_USERNAME": "trading", "SPRING_DATASOURCE_PASSWORD": "secret"}
        self.assertEqual(database_config(env)[0], "postgresql://localhost:55432/trading")

    def test_pending_or_lost_database_prevents_new_request(self):
        db = FakeDatabase()
        never_collect = lambda *_: self.fail("unexpected API call")
        delay, keep = run_cycle(db, "secret", Path("unused"), collector=never_collect,
                                importer=lambda *_: 1, delay_fn=lambda *_: 0)
        self.assertTrue(keep)
        self.assertEqual(delay, 900)
        db.close()
        with self.assertRaises(ConnectionError):
            run_cycle(db, "secret", Path("unused"), collector=never_collect,
                      importer=lambda *_: 0, delay_fn=lambda *_: 0)

    def test_rate_limit_stops_loop(self):
        db = FakeDatabase()
        def collector(*_): return Path("run"), {"status": "failed", "actual_calls": 1, "error": "http_429"}
        delay, keep = run_cycle(db, "secret", Path("unused"), collector=collector,
                                importer=lambda *_: 0, delay_fn=lambda *_: 0)
        self.assertFalse(keep)
        self.assertEqual(delay, 0)

    def test_kst_midnight_maps_to_utc_hour(self):
        now = datetime.fromisoformat("2026-11-21T00:00:08+09:00")
        begin, end = hourly_window(now)
        self.assertEqual(begin, datetime(2026, 11, 20, 15, tzinfo=timezone.utc))
        self.assertEqual(end - begin, timedelta(minutes=1))

    def test_hourly_only_collects_after_reservation_and_keeps_the_next_hour(self):
        slot = datetime(2026, 11, 20, 15, tzinfo=timezone.utc)
        for elapsed, reserved, result in ((60, True, None), (10, False, None), (10, True, "success"),
                                          (10, True, "http_429"), (10, True, "import_pending")):
            with self.subTest(elapsed=elapsed, reserved=reserved, result=result):
                now = slot + timedelta(seconds=elapsed)
                connection = unittest.mock.Mock()
                connection.execute.return_value.fetchone.return_value = (now,)
                collector = unittest.mock.Mock(return_value=(Path("saved"), {
                    "status": "failed" if result == "http_429" else "success",
                    "error": "http_429" if result == "http_429" else None,
                    "actual_calls": 1,
                }))
                importer = unittest.mock.Mock(side_effect=[0, int(result == "import_pending")])
                with patch.object(run_population_loop, "claim_hour", return_value="claim" if reserved else None) as claim:
                    delay = run_hourly_cycle(connection, "key", Path("output"), collector, importer)
                self.assertEqual(delay, 3600 - elapsed)
                self.assertEqual(claim.call_count, int(elapsed < 60))
                self.assertEqual(collector.call_count, int(result is not None))
                if result is not None:
                    save = connection.execute.call_args_list[-2].args[1]
                    self.assertEqual(save, ("success", None, "claim") if result == "success"
                                     else ("failed", result, "claim"))


if __name__ == "__main__": unittest.main()
