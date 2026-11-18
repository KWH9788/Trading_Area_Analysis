"""Verify the fixed D4 analysis input against the saved raw files and PostgreSQL."""
import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from check_quarter_raw import inspect, SOURCES, QUARTERS

ROOT = Path(__file__).resolve().parents[1]
SEOUL = timezone(timedelta(hours=9))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(content):
    return hashlib.sha256(content).hexdigest()


def quarterly(db, version):
    run = version["run"]
    directory = ROOT / "data/raw/seoul-quarter-probes" / run
    result = inspect(directory)
    require(result["passed"], "quarterly raw quality checks failed")
    require(result["manifest_sha256"] == version["manifest_sha256"], "quarterly manifest changed")
    require([g["pages_sha256"] for g in result["groups"]] == version["pages_sha256"], "quarterly pages changed")
    selected = {}
    for page in sorted(directory.glob("*-*-*-*.json")):
        source, quarter, *_ = page.stem.split("-")
        content = page.read_bytes()
        for row in json.loads(content)[SOURCES[source]]["row"]:
            if row["TRDAR_CD"] not in ("3110002", "3110003") or row["SVC_INDUTY_CD"] != "CS100010":
                continue
            key = source, quarter, row["TRDAR_CD"], row["SVC_INDUTY_CD"]
            require(key not in selected, "duplicate quarterly target row")
            selected[key] = row, page.name, digest(content)
    expected = {(s, q, a, "CS100010") for s in SOURCES for q in QUARTERS for a in ("3110002", "3110003")}
    rows = db.execute("SELECT source,quarter,area_code,industry_code,raw_json,raw_file,raw_sha256 "
                      "FROM quarterly_observation WHERE probe_id=%s", (run,)).fetchall()
    require(list(QUARTERS) == version["quarters"] and len(rows) == version["stored_rows"]
            and set(selected) == expected and {r[:4] for r in rows} == expected and len(rows) == len(expected),
            "quarterly target keys or counts differ")
    for *key, body, name, sha in rows:
        require(selected[tuple(key)] == (json.loads(body), name, sha), "quarterly stored row differs")
    raw_count = sum(g["rows"] for g in result["groups"])
    page_count = sum(g["pages"] for g in result["groups"])
    manifest = json.loads((directory / "run.json").read_bytes())
    calls_made = manifest["actual_calls"]
    start, finish = (datetime.fromisoformat(manifest[field]) for field in ("started_utc", "finished_utc"))
    require(start <= finish and page_count <= calls_made <= manifest["max_calls"], "invalid quarterly collection history")
    imports = db.execute("SELECT pages,read_rows,inserted_rows,duplicate_rows,outside_selection,scan_status,"
                         "api_calls,api_retries FROM quarterly_import_run WHERE probe_id=%s ORDER BY imported_at",
                         (run,)).fetchall()
    require(imports, "quarterly import history missing")
    for pages, read, inserted, duplicate, outside, status, calls, retries in imports:
        require((pages, read, status) == (page_count, raw_count, "pages_read")
                and inserted + duplicate == len(rows) and read == inserted + duplicate + outside
                and (calls is None or calls == calls_made)
                and (retries is None or calls is not None and retries == calls - pages),
                "quarterly import counts differ")
    return {"run": run, "quarters": QUARTERS, "pages": page_count, "raw_rows": raw_count,
            "stored_rows": len(rows), "calls": calls_made, "retries": manifest.get("retry_count"),
            "collection_seconds": (finish - start).total_seconds(),
            "imports": [dict(zip(("pages", "read", "inserted", "duplicate", "outside", "status", "calls", "retries"), item))
                        for item in imports]}


def population(db, versions):
    checks, keys = [], set()
    for item in versions:
        run, folder = item["run"], item["folder"]
        directory = ROOT / "data/raw" / folder / run
        manifest_bytes = (directory / "run.json").read_bytes()
        raw = (directory / "population.json").read_bytes()
        sha = digest(raw)
        require(digest(manifest_bytes) == item["manifest_sha256"] and sha == item["raw_sha256"],
                f"{run}: input files changed")
        report, response = json.loads(manifest_bytes), json.loads(raw)
        mode = report["mode"]
        start, finish = (datetime.fromisoformat(report[field]) for field in ("started_utc", "finished_utc"))
        if mode == "authenticated_http":
            source = report["sources"]["population"]
            require((source["query"], source["status"], source["records"]) == ("1/1/POI009", "success", 1),
                    f"{run}: invalid archived source")
            collected, basis, calls, retries = start, "run_start_approx", None, None
        else:
            calls, retries = report["actual_calls"], report["retry_count"]
            require(mode == "population_snapshot" and report["status"] == "success"
                    and report["requested_area"] == "POI009" and report["records"] == 1
                    and type(calls) is int and type(retries) is int and 1 <= calls <= 2 and retries == calls - 1,
                    f"{run}: invalid collection history")
            collected, basis = datetime.fromisoformat(report["collected_utc"]), "response_received"
        city = response["CITYDATA"]
        entries = city["LIVE_PPLTN_STTS"]
        require(response["RESULT"]["RESULT.CODE"] == "INFO-000" and city["AREA_CD"] == "POI009"
                and len(entries) == 1 and entries[0]["AREA_CD"] == "POI009", f"{run}: invalid area or response")
        row = entries[0]
        observed = datetime.strptime(row["PPLTN_TIME"], "%Y-%m-%d %H:%M").replace(tzinfo=SEOUL)
        require(item["area_code"] == "POI009" and observed == datetime.fromisoformat(item["observed_at"]),
                f"{run}: observation does not match frozen input")
        bounds = [row[field] for field in ("AREA_PPLTN_MIN", "AREA_PPLTN_MAX")]
        require(all(isinstance(v, str) and re.fullmatch(r"[0-9]+", v) for v in bounds), f"{run}: invalid range type")
        low, high = map(int, bounds)
        require(0 <= low <= high <= 2147483647 and observed <= collected and start <= collected <= finish,
                f"{run}: invalid bounds or timestamps")
        require(observed not in keys, f"{run}: duplicate observation time")
        keys.add(observed)
        stored = db.execute("SELECT population_min,population_max,first_collected_at,first_source_run "
                            "FROM population_observation WHERE area_code='POI009' AND observed_at=%s",
                            (observed,)).fetchall()
        require(stored == [(low, high, collected, run)], f"{run}: stored observation differs")
        history = db.execute("SELECT r.source_kind,r.area_code,r.observed_at,r.collected_at,r.collected_time_basis,"
                             "r.raw_sha256,r.outcome,c.status FROM population_import_run r "
                             "LEFT JOIN collection_run c ON c.id=r.id WHERE r.source_run=%s", (run,)).fetchall()
        require(sum(h[6] == "inserted" for h in history) == 1 and all(
            h[:6] == (mode, "POI009", observed, collected, basis, sha)
            and h[6] in ("inserted", "duplicate") and h[7] == "success" for h in history),
            f"{run}: import history differs")
        age = (collected - observed).total_seconds()
        checks.append({"run": run, "observed_at": observed.isoformat(), "collected_at": collected.isoformat(),
                       "range": [low, high], "age_at_collection_seconds": age,
                       "freshness_at_collection": "within_window" if age <= 3600 else "stale",
                       "collection_seconds": (finish - start).total_seconds(), "calls": calls,
                       "retries": retries, "inserted": 1, "duplicates": len(history) - 1})
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    import psycopg
    try:
        version = json.loads((ROOT / "evals/d4-input-v1.json").read_bytes())
        with psycopg.connect(os.environ["D4_QUARTER_DSN"], connect_timeout=10) as quarter_db:
            quarter_db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            quarters = quarterly(quarter_db, version["quarterly"])
        with psycopg.connect(os.environ["D4_POPULATION_DSN"], connect_timeout=10) as population_db:
            population_db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            observations = population(population_db, version["population"])
        report = {"version": version["version"], "passed": True, "quarterly": quarters, "population": observations,
                  "population_mapping": "unmapped"}
        output = json.dumps(report, ensure_ascii=False, indent=2)
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            with args.report.open("x", encoding="utf-8") as file:
                file.write(output + "\n")
        print(output)
    except psycopg.Error:
        print("D4 check failed: PostgreSQL connection or query error.", file=sys.stderr)
        return 1
    except (OSError, KeyError, TypeError, ValueError) as exc:
        print(f"D4 check failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
