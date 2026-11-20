"""Opt-in tests; point D3_TEST_DB=1 and datasource variables at an isolated DB."""
import os
from datetime import timedelta
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import types
import unittest
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from run_population_loop import CollectorAlreadyRunning, claim_hour, database_lock, import_pending, wait_seconds


@unittest.skipUnless(os.environ.get("D3_TEST_DB") == "1", "requires explicitly configured isolated PostgreSQL test DB")
class PostgreSQLLockTests(unittest.TestCase):
    def test_hour_reservation_survives_new_session_and_expired_window_is_rejected(self):
        with database_lock(os.environ) as db:
            now = db.execute("SELECT clock_timestamp()").fetchone()[0]
            start, stop = now - timedelta(seconds=10), now + timedelta(minutes=1)
            self.assertIsNone(claim_hour(db, now - timedelta(minutes=2), now - timedelta(minutes=1)))
            claim = claim_hour(db, start, stop)
            self.assertIsNotNone(claim)
        with database_lock(os.environ) as successor:
            try:
                self.assertIsNone(claim_hour(successor, start, stop))
            finally:
                successor.execute("DELETE FROM collection_run WHERE id=%s", (claim,))

    def test_two_connections_exclude_each_other_and_release(self):
        with database_lock(os.environ) as first:
            self.assertEqual(first.execute("SELECT 1").fetchone()[0], 1)
            with self.assertRaises(CollectorAlreadyRunning):
                with database_lock(os.environ): self.fail("second collector obtained lock")
        with database_lock(os.environ) as successor:
            self.assertEqual(successor.execute("SELECT 1").fetchone()[0], 1)

    def test_database_session_loss_releases_lock(self):
        import psycopg
        from run_population_loop import database_config
        url, user, password = database_config(os.environ)
        with database_lock(os.environ) as first:
            pid = first.execute("SELECT pg_backend_pid()").fetchone()[0]
            with psycopg.connect(url, user=user, password=password, autocommit=True) as control:
                self.assertTrue(control.execute("SELECT pg_terminate_backend(%s)", (pid,)).fetchone()[0])
            with self.assertRaises(psycopg.Error): first.execute("SELECT 1")
            with database_lock(os.environ) as successor:
                self.assertEqual(successor.execute("SELECT 1").fetchone()[0], 1)

    def test_independent_process_exit_allows_handoff(self):
        code = ("import os,sys; sys.path.insert(0,'scripts'); "
                "from run_population_loop import database_lock; "
                "ctx=database_lock(os.environ); ctx.__enter__(); "
                "print('LOCKED',flush=True); sys.stdin.readline(); ctx.__exit__(None,None,None)")
        child = subprocess.Popen([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[2],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            self.assertEqual(child.stdout.readline().strip(), "LOCKED")
            with self.assertRaises(CollectorAlreadyRunning):
                with database_lock(os.environ): self.fail("second process obtained lock")
            child.terminate()
            child.wait(timeout=10)
            deadline = time.monotonic() + 10
            while True:
                try:
                    with database_lock(os.environ): break
                except CollectorAlreadyRunning:
                    if time.monotonic() >= deadline: raise
                    time.sleep(0.1)
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait(timeout=10)
            for stream in (child.stdin, child.stdout, child.stderr): stream.close()

    def test_latest_success_controls_restart_wait(self):
        import psycopg
        from run_population_loop import database_config
        url, user, password = database_config(os.environ)
        marker = uuid.uuid4()
        with psycopg.connect(url, user=user, password=password, autocommit=True) as db:
            try:
                db.execute("INSERT INTO population_import_run (id,source_run,source_kind,area_code,observed_at,collected_at,collected_time_basis,raw_sha256,outcome,stored_at) VALUES (%s,%s,%s,%s,clock_timestamp(),clock_timestamp()-INTERVAL '1 hour',%s,%s,%s,clock_timestamp()-INTERVAL '5 minutes')",
                           (marker, "test-run", "population_snapshot", "POI009", "response_received", "0" * 64, "inserted"))
                remaining = wait_seconds(db)
                self.assertGreaterEqual(remaining, 590)
                self.assertLessEqual(remaining, 600)
                db.execute("UPDATE population_import_run SET stored_at=NULL, collected_at=clock_timestamp()-INTERVAL '5 minutes' WHERE id=%s", (marker,))
                remaining = wait_seconds(db)
                self.assertGreaterEqual(remaining, 590)
                self.assertLessEqual(remaining, 600)
            finally:
                db.execute("DELETE FROM population_import_run WHERE id=%s", (marker,))

    def test_missing_observation_is_not_hidden_by_import_history(self):
        marker = uuid.uuid4()
        run_id = "20250101T000000Z-" + uuid.uuid4().hex[:8]
        with tempfile.TemporaryDirectory() as tmp, database_lock(os.environ) as db:
            directory = Path(tmp) / run_id
            directory.mkdir()
            (directory / "run.json").write_text(json.dumps({"mode": "population_snapshot", "status": "success"}), encoding="utf-8")
            (directory / "population.json").write_bytes(b"test-payload")
            digest = hashlib.sha256(b"test-payload").hexdigest()
            try:
                db.execute("INSERT INTO population_import_run (id,source_run,source_kind,area_code,observed_at,collected_at,collected_time_basis,raw_sha256,outcome) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                           (marker, run_id, "population_snapshot", "POI009", "2001-01-01T00:00:00Z", "2001-01-01T00:01:00Z", "response_received", digest, "inserted"))
                calls = []
                def runner(*args, **kwargs):
                    calls.append(1)
                    db.execute("INSERT INTO population_observation VALUES (%s,%s,%s,%s,%s,%s)",
                               ("POI009", "2001-01-01T00:00:00Z", 1, 2, "2001-01-01T00:01:00Z", run_id))
                    return types.SimpleNamespace(returncode=0)
                self.assertEqual(import_pending(Path(tmp), db, runner), 0)
                self.assertEqual(import_pending(Path(tmp), db, runner), 0)
                self.assertEqual(len(calls), 1)
            finally:
                db.execute("DELETE FROM population_observation WHERE first_source_run=%s", (run_id,))
                db.execute("DELETE FROM population_import_run WHERE id=%s", (marker,))


if __name__ == "__main__": unittest.main()
