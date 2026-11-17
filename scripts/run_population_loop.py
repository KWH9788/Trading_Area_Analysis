"""Run one local population collector at a time, with a bounded polling interval."""
import argparse
import contextlib
import getpass
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from collect_population_snapshot import ROOT, collect

OUTPUT = ROOT / "data/raw/seoul-population-snapshots"
LOCK = ROOT / "workspace/population-loop.lock"
INTERVAL_SECONDS = 900


@contextlib.contextmanager
def local_lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as file:
        file.seek(0, os.SEEK_END)
        if file.tell() == 0:
            file.write(b"0")
            file.flush()
        file.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            file.seek(0)
            if os.name == "nt":
                msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(file.fileno(), fcntl.LOCK_UN)


def database_id(environ):
    url = environ.get("SPRING_DATASOURCE_URL", "")
    user = environ.get("SPRING_DATASOURCE_USERNAME", "")
    if not url.startswith("jdbc:postgresql://") or not user or not environ.get("SPRING_DATASOURCE_PASSWORD"):
        raise ValueError("Set PostgreSQL datasource URL, username and password")
    return hashlib.sha256((url + "\0" + user).encode()).hexdigest()


def import_pending(output, target_id, runner=subprocess.run):
    """Retry saved snapshots until imported; markers are local to this DB URL and account."""
    pending = 0
    for run in sorted(output.iterdir()):
        if not run.is_dir() or not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}", run.name):
            continue
        try:
            report = json.loads((run / "run.json").read_text(encoding="utf-8"))
            if report.get("mode") != "population_snapshot" or report.get("status") != "success":
                continue
            marker = run / ("imported-" + target_id + ".json")
            if marker.exists():
                continue
            # The fixed relative path and validated run ID keep shell arguments unambiguous on Windows.
            arg = "--args=--population-import-dir=../data/raw/seoul-population-snapshots/" + run.name
            command = ["cmd.exe", "/d", "/c", "gradlew.bat", "bootRun", arg] if os.name == "nt" else ["./gradlew", "bootRun", arg]
            completed = runner(command, cwd=ROOT / "backend", capture_output=True, timeout=180)
            if completed.returncode != 0:
                pending += 1
                print(f"Import pending: {run.name} (exit {completed.returncode})", flush=True)
                continue
            temporary = run / (marker.name + ".tmp")
            temporary.write_text(json.dumps({"database_id": target_id, "source_run": run.name}), encoding="utf-8")
            temporary.replace(marker)
            print(f"Imported: {run.name}", flush=True)
        except (OSError, ValueError, TypeError, subprocess.TimeoutExpired):
            pending += 1
            print(f"Import pending: {run.name}", flush=True)
    return pending


def main():
    parser = argparse.ArgumentParser(description="Poll POI009 every 15 minutes until stopped; key stays in memory.")
    parser.add_argument("--acknowledge-http", action="store_true", required=True)
    parser.parse_args()
    try:
        target = database_id(os.environ)
        OUTPUT.mkdir(parents=True, exist_ok=True)
        with local_lock(LOCK):
            key = getpass.getpass("Seoul API key (input hidden): ").strip()
            if not re.fullmatch(r"[A-Za-z0-9]+", key) or key == "sample":
                raise ValueError("Invalid private API key")
            print("Polling POI009 every 15 minutes; at most two calls per cycle. Stop with Ctrl+C.", flush=True)
            while True:
                import_pending(OUTPUT, target)
                run, report = collect(key, OUTPUT)
                print(f"Collection: {run.name} {report['status']} calls={report['actual_calls']}", flush=True)
                if report["status"] == "success":
                    import_pending(OUTPUT, target)
                elif report.get("error") in ("http_429", "invalid_response"):
                    print("Collection stopped; check the API response or rate limit before restarting.", flush=True)
                    return 1
                time.sleep(INTERVAL_SECONDS)
    except KeyboardInterrupt:
        print("Stopped.")
        return 0
    except (ValueError, OSError):
        # Do not expose exception text: it can contain local paths or credentials.
        print("Unable to start: check DB environment, key format and whether another loop is running.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
