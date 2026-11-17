"""Collect one POI009 population response using a hidden, non-persisted API key."""
import argparse
import getpass
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent
AREA = "POI009"


def collect(key, output_root, opener=urlopen, sleeper=time.sleep):
    if not re.fullmatch(r"[A-Za-z0-9]+", key) or key == "sample":
        raise ValueError("Invalid private API key")
    started = datetime.now(timezone.utc)
    run = output_root / (started.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8])
    run.mkdir(parents=True, exist_ok=False)
    report = {"mode": "population_snapshot", "requested_area": AREA, "started_utc": started.isoformat(),
              "finished_utc": None, "status": "running", "actual_calls": 0, "retry_count": 0, "max_calls": 2}

    def save():
        tmp = run / "run.json.tmp"
        tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(run / "run.json")

    save()
    try:
        for attempt in range(2):
            if attempt:
                report["retry_count"] += 1
                sleeper(1)
            report["actual_calls"] += 1
            save()
            try:
                with opener(f"http://openapi.seoul.go.kr:8088/{key}/json/citydata/1/1/{AREA}/", timeout=15) as response:
                    raw = response.read()
                collected = datetime.now(timezone.utc)
                break
            except HTTPError as exc:
                if attempt == 1 or not 500 <= exc.code <= 599:
                    report["error"] = f"http_{exc.code}" if isinstance(exc.code, int) else "http_error"
                    raise
            except (URLError, TimeoutError, ConnectionError):
                if attempt == 1:
                    report["error"] = "network_error"
                    raise
        if key.encode() in raw:
            raise ValueError("response_contains_key")
        data = json.loads(raw)
        if data.get("RESULT", {}).get("RESULT.CODE") != "INFO-000":
            raise ValueError("api_error")
        city = data.get("CITYDATA", {})
        rows = city.get("LIVE_PPLTN_STTS") if isinstance(city, dict) else None
        if city.get("AREA_CD") != AREA or not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict) or rows[0].get("AREA_CD") != AREA:
            raise ValueError("unexpected_place_or_population")
        row = rows[0]
        datetime.strptime(row.get("PPLTN_TIME", ""), "%Y-%m-%d %H:%M")
        lo, hi = row.get("AREA_PPLTN_MIN"), row.get("AREA_PPLTN_MAX")
        if not isinstance(lo, str) or not isinstance(hi, str) or not re.fullmatch(r"[0-9]+", lo) or not re.fullmatch(r"[0-9]+", hi) or int(lo) > int(hi) or int(hi) > 2147483647:
            raise ValueError("invalid_population_range")
        (run / "population.json").write_bytes(raw)
        report.update(status="success", collected_utc=collected.isoformat(), records=1)
    except (HTTPError, URLError, TimeoutError, ConnectionError):
        report["status"] = "failed"
        report.setdefault("error", "network_error")
    except (ValueError, TypeError, AttributeError, KeyError):
        report.update(status="failed", error="invalid_response")
    except OSError:
        report.update(status="failed", error="local_io_error")
    except KeyboardInterrupt:
        report.update(status="interrupted", error="interrupted")
        raise
    finally:
        report["finished_utc"] = datetime.now(timezone.utc).isoformat()
        save()
    return run, report


def main():
    parser = argparse.ArgumentParser(description="One place, at most two HTTP requests; key is not stored.")
    parser.add_argument("--acknowledge-http", action="store_true", required=True)
    parser.parse_args()
    try:
        key = getpass.getpass("Seoul API key (input hidden): ").strip()
        run, report = collect(key, ROOT / "data/raw/seoul-population-snapshots")
    except (ValueError, OSError):
        print("Invalid key or unable to write output.")
        return 1
    print(f"Population run: {run}")
    print(f"status={report['status']} calls={report['actual_calls']} retries={report['retry_count']} error={report.get('error', '')}")
    return 0 if report["status"] == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
