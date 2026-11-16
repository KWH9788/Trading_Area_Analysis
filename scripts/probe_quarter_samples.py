"""Bounded, explicitly partial exploration of quarterly Seoul trade data."""
import getpass
import hashlib
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen
from urllib.error import HTTPError, URLError
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent
QUARTERS = ("20251", "20252")
AREAS = ("3110002", "3110003")
INDUSTRY = "CS100010"
SERVICES = {"sales": "VwsmTrdarSelngQq", "stores": "VwsmTrdarStorQq"}
PAGE_SIZE = 1000
MAX_PAGES = 30
FULL_MAX_PAGES = 100
FULL_MAX_CALLS = 220
MAX_ATTEMPTS = 2


class CallBudgetExceeded(Exception):
    pass


class ProbeValidationError(Exception):
    def __init__(self, code):
        self.code = code


def probe(key, output_root, opener=urlopen, full_scan=False, progress=None, restart_from=None):
    if not re.fullmatch(r"[A-Za-z0-9]+", key) or key == "sample":
        raise ValueError("Invalid private key")
    previous_pages = {}
    if restart_from is not None:
        previous = json.loads((restart_from / "run.json").read_text(encoding="utf-8"))
        if (previous.get("mode") != "bounded_probe" or previous.get("page_size") != PAGE_SIZE
                or previous.get("areas") != list(AREAS) or previous.get("industry") != INDUSTRY
                or previous.get("full_scan_requested", False) != full_scan):
            raise ValueError("Incompatible previous probe")
        for item in previous["results"]:
            group = (item.get("source"), item.get("quarter"))
            pages = item.get("pages")
            if (group in previous_pages or group[0] not in SERVICES or group[1] not in QUARTERS
                    or type(pages) is not int or pages < 0 or pages > (FULL_MAX_PAGES if full_scan else MAX_PAGES)):
                raise ValueError("Invalid previous probe results")
            previous_pages[group] = pages
    stamp = datetime.now(timezone.utc)
    run = output_root / (stamp.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8])
    run.mkdir(parents=True, exist_ok=False)
    results = []
    total_calls = 0
    retry_count = 0

    def checkpoint(finished=False):
        report = {"started_utc": stamp.isoformat(),
                  "finished_utc": datetime.now(timezone.utc).isoformat() if finished else None,
                  "mode": "bounded_probe", "areas": AREAS, "industry": INDUSTRY,
                  "page_size": PAGE_SIZE, "max_pages_per_quarter_source": FULL_MAX_PAGES if full_scan else MAX_PAGES,
                  "full_scan_requested": full_scan, "actual_calls": total_calls,
                  "retry_count": retry_count, "max_calls": FULL_MAX_CALLS if full_scan else 4 * MAX_PAGES, "results": results}
        if restart_from is not None:
            report["restarted_from"] = restart_from.name
        temporary = run / "run.json.tmp"
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(run / "run.json")
        return report

    checkpoint()
    for name, service in SERVICES.items():
        for quarter in QUARTERS:
            entry = {"source": name, "quarter": quarter, "pages": 0, "calls": 0,
                     "rows_read": 0, "outside_selection": 0, "status": "running", "matches": []}
            results.append(entry)
            seen = set()
            page_hashes = set()
            try:
                for page in range(FULL_MAX_PAGES if full_scan else MAX_PAGES):
                    start = 1 + PAGE_SIZE * page
                    end = start + PAGE_SIZE - 1
                    url = f"http://openapi.seoul.go.kr:8088/{key}/json/{service}/{start}/{end}/{quarter}/"
                    for attempt in range(MAX_ATTEMPTS):
                        if total_calls >= (FULL_MAX_CALLS if full_scan else 4 * MAX_PAGES):
                            raise CallBudgetExceeded()
                        if attempt:
                            retry_count += 1
                            time.sleep(1)
                        total_calls += 1
                        entry["calls"] += 1
                        checkpoint()
                        try:
                            with opener(url, timeout=30) as response:
                                raw = response.read()
                            break
                        except HTTPError as exc:
                            if attempt + 1 >= MAX_ATTEMPTS or not 500 <= exc.code <= 599:
                                raise
                        except (URLError, TimeoutError, ConnectionError):
                            if attempt + 1 >= MAX_ATTEMPTS:
                                raise
                    if key.encode() in raw:
                        raise ProbeValidationError("response_contains_key")
                    if page < previous_pages.get((name, quarter), 0):
                        previous_path = restart_from / f"{name}-{quarter}-{start}-{end}.json"
                        if hashlib.sha256(previous_path.read_bytes()).digest() != hashlib.sha256(raw).digest():
                            raise ProbeValidationError("restart_source_changed")
                    digest = hashlib.sha256(raw).hexdigest()
                    if digest in page_hashes:
                        raise ProbeValidationError("repeated_page")
                    page_hashes.add(digest)
                    data = json.loads(raw)
                    top_result = data.get("RESULT") if isinstance(data, dict) else None
                    if isinstance(top_result, dict) and top_result.get("CODE") == "INFO-200" and page == 0:
                        (run / f"{name}-{quarter}-{start}-{end}.json").write_bytes(raw)
                        entry["pages"] += 1
                        entry["status"] = "targets_missing"
                        entry["reason"] = "source_no_data"
                        entry["complete_scan"] = True
                        break
                    obj = data.get(service, {}) if isinstance(data, dict) else {}
                    if not isinstance(obj, dict) or not isinstance(obj.get("RESULT"), dict) or obj["RESULT"].get("CODE") != "INFO-000":
                        api_result = top_result if isinstance(top_result, dict) else obj.get("RESULT", {}) if isinstance(obj, dict) else {}
                        api_code = api_result.get("CODE") if isinstance(api_result, dict) else None
                        if isinstance(api_code, str) and re.fullmatch(r"(?:INFO|ERROR)-[0-9]{3}", api_code):
                            entry["api_code"] = api_code
                        raise ProbeValidationError("api_error")
                    rows = obj.get("row")
                    total = obj.get("list_total_count")
                    if not isinstance(rows, list) or not rows or len(rows) > PAGE_SIZE or not isinstance(total, int) or total < start + len(rows) - 1:
                        raise ProbeValidationError("invalid_page_or_total")
                    if any(not isinstance(row, dict) or row.get("STDR_YYQU_CD") != quarter for row in rows):
                        raise ProbeValidationError("unexpected_period")
                    if "total" in entry and entry["total"] != total:
                        raise ProbeValidationError("total_changed")
                    entry["total"] = total
                    if len(rows) != min(PAGE_SIZE, total - start + 1):
                        raise ProbeValidationError("unexpected_page_size")
                    next_seen = seen.copy()
                    selected_on_page = 0
                    for row in rows:
                        area = row.get("TRDAR_CD")
                        if area in AREAS and row.get("SVC_INDUTY_CD") == INDUSTRY:
                            if area in next_seen:
                                raise ProbeValidationError("duplicate_target")
                            next_seen.add(area)
                            selected_on_page += 1
                    (run / f"{name}-{quarter}-{start}-{end}.json").write_bytes(raw)
                    seen = next_seen
                    entry["pages"] += 1
                    entry["rows_read"] += len(rows)
                    entry["outside_selection"] += len(rows) - selected_on_page
                    entry["matches"] = sorted(seen)
                    checkpoint()
                    if progress and (page == 0 or (page + 1) % 10 == 0 or start + len(rows) - 1 >= total):
                        progress(f"{name} {quarter}: {start + len(rows) - 1}/{total} rows")
                    if len(seen) == len(AREAS) and not full_scan:
                        entry["status"] = "targets_found"
                        entry["complete_scan"] = end >= total
                        break
                    if start + len(rows) - 1 >= total:
                        entry["status"] = "targets_found" if len(seen) == len(AREAS) else "targets_missing"
                        entry["complete_scan"] = True
                        break
                else:
                    entry["status"] = "page_limit"
                    entry["complete_scan"] = False
            except CallBudgetExceeded:
                entry["status"] = "call_budget_exhausted"
                entry["complete_scan"] = False
            except ProbeValidationError as exc:
                entry["status"] = "failed"
                entry["error"] = exc.code
            except HTTPError as exc:
                entry["status"] = "failed"
                entry["error"] = f"http_{exc.code}" if isinstance(exc.code, int) else "http_error"
            except (URLError, TimeoutError, ConnectionError):
                entry["status"] = "failed"
                entry["error"] = "network_error"
            except (json.JSONDecodeError, UnicodeDecodeError):
                entry["status"] = "failed"
                entry["error"] = "invalid_json"
            except OSError:
                entry["status"] = "failed"
                entry["error"] = "local_io_error"
            except Exception:
                # Do not expose exception text: it may contain the API key.
                entry["status"] = "failed"
                entry["error"] = "unexpected_error"
            checkpoint()
    report = checkpoint(finished=True)
    return run, report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="HTTP exposes the API key in transit.")
    parser.add_argument("--acknowledge-http", action="store_true", required=True)
    parser.add_argument("--full-scan", action="store_true")
    parser.add_argument("--restart-from", type=Path, help="Reread a previous run from the beginning and compare saved pages")
    args = parser.parse_args()
    try:
        key = getpass.getpass("Seoul API key (input hidden): ").strip()
        path, report = probe(key, ROOT / "data" / "raw" / "seoul-quarter-probes", full_scan=args.full_scan,
                             progress=lambda message: print(message, flush=True), restart_from=args.restart_from)
    except (OSError, ValueError, KeyError, TypeError):
        print("Key, previous run or local output directory is invalid.")
        sys.exit(1)
    print(f"Probe run: {path}")
    for item in report["results"]:
        print(f"{item['source']} {item['quarter']}: {item['status']} pages={item['pages']} calls={item['calls']} matches={','.join(item['matches'])} error={item.get('error', '')}")
    sys.exit(0 if all(item["status"] == "targets_found" for item in report["results"]) else 1)
