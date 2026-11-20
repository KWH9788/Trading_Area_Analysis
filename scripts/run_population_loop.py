"""Run a PostgreSQL-coordinated population collector with a bounded polling interval."""
import argparse
import contextlib
from datetime import timedelta, timezone
import getpass
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from collect_population_snapshot import ROOT, collect

OUTPUT = ROOT / "data/raw/seoul-population-snapshots"
INTERVAL_SECONDS = 900
LOCK_KEYS = (83541, 9009)
HOURLY_SOURCE = "population_hourly:POI009"
HOURLY_GRACE_SECONDS = 60


class CollectorAlreadyRunning(Exception):
    pass


def database_config(environ):
    url = environ.get("SPRING_DATASOURCE_URL", "")
    user = environ.get("SPRING_DATASOURCE_USERNAME", "")
    if not url.startswith("jdbc:postgresql://") or not user or not environ.get("SPRING_DATASOURCE_PASSWORD"):
        raise ValueError("Set PostgreSQL datasource URL, username and password")
    return url.removeprefix("jdbc:"), user, environ["SPRING_DATASOURCE_PASSWORD"]


@contextlib.contextmanager
def database_lock(environ, connector=None):
    if connector is None:
        import psycopg
        connector = psycopg.connect
    url, user, password = database_config(environ)
    connection = connector(url, user=user, password=password, autocommit=True, connect_timeout=10)
    try:
        if not connection.execute("SELECT pg_try_advisory_lock(%s, %s)", LOCK_KEYS).fetchone()[0]:
            raise CollectorAlreadyRunning()
        yield connection
    finally:
        connection.close()


def wait_seconds(connection):
    """Use DB write time to conservatively space requests after restart or host handoff."""
    row = connection.execute("SELECT EXTRACT(EPOCH FROM (MAX(COALESCE(stored_at, collected_at)) + INTERVAL '15 minutes' - clock_timestamp())) "
                             "FROM population_import_run WHERE area_code='POI009'").fetchone()
    seconds = row[0]
    if seconds is None:
        return 0
    if seconds > INTERVAL_SECONDS + 60:
        raise ValueError("Last collection time is unexpectedly in the future")
    return max(0, math.ceil(seconds))


def import_pending(output, connection, runner=subprocess.run):
    """Retry saved snapshots absent from this database, comparing raw hashes first."""
    pending = 0
    for run in sorted(output.iterdir()):
        if not run.is_dir() or not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}", run.name):
            continue
        try:
            report = json.loads((run / "run.json").read_text(encoding="utf-8"))
            if report.get("mode") != "population_snapshot" or report.get("status") != "success":
                continue
            sha = hashlib.sha256((run / "population.json").read_bytes()).hexdigest()
            existing = connection.execute("SELECT r.raw_sha256, (o.area_code IS NOT NULL) FROM population_import_run r "
                                          "LEFT JOIN population_observation o ON o.area_code=r.area_code AND o.observed_at=r.observed_at "
                                          "WHERE r.source_run=%s AND r.source_kind='population_snapshot'", (run.name,)).fetchall()
            if any(row[0] == sha and row[1] for row in existing):
                continue
            if existing and not any(row[0] == sha for row in existing):
                pending += 1
                print(f"Import pending: {run.name} (raw file changed)", flush=True)
                continue
            # The fixed relative path and validated run ID keep shell arguments unambiguous on Windows.
            arg = "--args=--population-import-dir=../data/raw/seoul-population-snapshots/" + run.name
            command = ["cmd.exe", "/d", "/c", "gradlew.bat", "bootRun", arg] if os.name == "nt" else ["sh", "gradlew", "bootRun", arg]
            if jar := os.environ.get("TRADING_IMPORT_JAR"):
                command = ["java", "-jar", jar, arg.removeprefix("--args=")]
            completed = runner(command, cwd=ROOT / "backend", capture_output=True, timeout=180)
            if completed.returncode != 0:
                pending += 1
                print(f"Import pending: {run.name} (exit {completed.returncode})", flush=True)
                continue
            print(f"Imported: {run.name}", flush=True)
        except (OSError, ValueError, TypeError, subprocess.TimeoutExpired):
            pending += 1
            print(f"Import pending: {run.name}", flush=True)
    return pending


def run_cycle(connection, key, output, collector=collect, importer=import_pending, delay_fn=wait_seconds):
    """One cycle: never issue a request after a detected DB/session failure."""
    connection.execute("SELECT 1")
    if importer(output, connection):
        print("Unimported data remains; retrying before another API request.", flush=True)
        return INTERVAL_SECONDS, True
    delay = delay_fn(connection)
    if delay:
        print(f"Waiting {delay} seconds since the latest stored collection.", flush=True)
        return delay, True
    connection.execute("SELECT 1")
    run, report = collector(key, output)
    print(f"Collection: {run.name} {report['status']} calls={report['actual_calls']}", flush=True)
    if report["status"] == "success":
        connection.execute("SELECT 1")
        importer(output, connection)
    elif report.get("error") in ("http_429", "invalid_response"):
        print("Collection stopped; check the API response or rate limit before restarting.", flush=True)
        return 0, False
    return INTERVAL_SECONDS, True


def hourly_window(now):
    # KST is UTC+09:00, so their hour boundaries coincide.
    start = now.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    stop = start + timedelta(seconds=HOURLY_GRACE_SECONDS)
    return start, stop


def claim_hour(connection, start, stop):
    claim = uuid5(NAMESPACE_URL, HOURLY_SOURCE + ":" + start.isoformat())
    result = connection.execute("""
        INSERT INTO collection_run (id, source, started_at, status)
        SELECT %s, %s, clock_timestamp(), 'running'
        WHERE clock_timestamp() >= %s AND clock_timestamp() < %s
        ON CONFLICT (id) DO NOTHING RETURNING id
        """, (claim, HOURLY_SOURCE, start, stop)).fetchone()
    return claim if result else None


def run_hourly_cycle(connection, key, output, collector=collect, importer=import_pending):
    now = connection.execute("SELECT clock_timestamp()").fetchone()[0]
    start, stop = hourly_window(now)
    connection.execute("""
        UPDATE collection_run SET status='failed', finished_at=clock_timestamp(), failure_reason='interrupted'
        WHERE source=%s AND status='running' AND started_at < %s
        """, (HOURLY_SOURCE, start))
    if importer(output, connection) == 0 and now < stop:
        claim = claim_hour(connection, start, stop)
        if claim is not None:
            run, report = collector(key, output)
            reason = report.get("error") or "collection_failed"
            if report["status"] == "success":
                reason = "import_pending" if importer(output, connection) else None
            connection.execute("""
                UPDATE collection_run SET status=%s, finished_at=clock_timestamp(), failure_reason=%s WHERE id=%s
                """, ("failed" if reason else "success", reason, claim))
            scheduled = start.astimezone(timezone(timedelta(hours=9))).isoformat(timespec="minutes")
            print(f"Hourly POI009 scheduled={scheduled} raw_run={run.name} "
                  f"status={reason or 'success'} calls={report['actual_calls']}", flush=True)
    current = connection.execute("SELECT clock_timestamp()").fetchone()[0]
    return max(1, math.ceil((start + timedelta(hours=1) - current).total_seconds()))


def read_key(key_file):
    if key_file is not None:
        value = key_file.read_text(encoding="utf-8").strip()
    elif sys.stdin.isatty():
        value = getpass.getpass("Seoul API key (input hidden): ").strip()
    else:
        raise ValueError("Use a terminal or --key-file for the Seoul key")
    if not re.fullmatch(r"[A-Za-z0-9]+", value) or value == "sample":
        raise ValueError("Invalid private API key")
    return value


def run_hourly(key):
    import psycopg
    print("Scheduled POI009 collection: first minute of every KST hour.", flush=True)
    while True:
        try:
            with database_lock(os.environ) as connection:
                while True:
                    time.sleep(run_hourly_cycle(connection, key, OUTPUT))
        except (CollectorAlreadyRunning, psycopg.OperationalError):
            print("Hourly collector is waiting for an available PostgreSQL session.", flush=True)
            time.sleep(10)


def main():
    parser = argparse.ArgumentParser(description="Run the manual or hourly PostgreSQL-coordinated POI009 collector.")
    parser.add_argument("--acknowledge-http", action="store_true", required=True)
    parser.add_argument("--hourly", action="store_true")
    parser.add_argument("--key-file", type=Path, help="Read the key from a protected local or mounted file")
    args = parser.parse_args()
    try:
        OUTPUT.mkdir(parents=True, exist_ok=True)
        if args.hourly:
            run_hourly(read_key(args.key_file))
            return 0
        with database_lock(os.environ) as connection:
            key = read_key(args.key_file)
            print("Polling POI009 every 15 minutes; at most two calls per cycle. Stop with Ctrl+C.", flush=True)
            while True:
                delay, keep_running = run_cycle(connection, key, OUTPUT)
                if not keep_running:
                    return 1
                time.sleep(delay)
    except KeyboardInterrupt:
        print("Stopped.")
        return 0
    except ModuleNotFoundError as exc:
        if exc.name == "psycopg":
            print("PostgreSQL driver missing. Install psycopg[binary]==3.3.9 in this Python environment.")
        else:
            print("A required Python module is missing.")
        return 1
    except CollectorAlreadyRunning:
        print("Another collector is active for this database.")
        return 1
    except Exception:
        # Do not expose exception text: it can contain local paths or credentials.
        print("Unable to start: check DB environment, key format and whether another loop is running.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
