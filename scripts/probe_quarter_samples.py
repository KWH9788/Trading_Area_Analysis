"""Bounded, explicitly partial exploration of quarterly Seoul trade data."""
import getpass
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen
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


def probe(key, output_root, opener=urlopen, full_scan=False):
    if not re.fullmatch(r"[A-Za-z0-9]+", key) or key == "sample":
        raise ValueError("Invalid private key")
    stamp = datetime.now(timezone.utc)
    run = output_root / (stamp.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8])
    run.mkdir(parents=True, exist_ok=False)
    results = []
    total_calls = 0
    for name, service in SERVICES.items():
        for quarter in QUARTERS:
            entry = {"source": name, "quarter": quarter, "pages": 0, "status": "failed", "matches": []}
            results.append(entry)
            seen = set()
            page_hashes = set()
            try:
                for page in range(FULL_MAX_PAGES if full_scan else MAX_PAGES):
                    if full_scan and total_calls >= FULL_MAX_CALLS:
                        entry["status"] = "call_budget_exhausted"
                        entry["complete_scan"] = False
                        break
                    start = 1 + PAGE_SIZE * page
                    end = start + PAGE_SIZE - 1
                    url = f"http://openapi.seoul.go.kr:8088/{key}/json/{service}/{start}/{end}/{quarter}/"
                    total_calls += 1
                    entry["pages"] += 1
                    with opener(url, timeout=30) as response:
                        raw = response.read()
                    if key.encode() in raw:
                        raise ValueError("response contains key")
                    digest = hashlib.sha256(raw).hexdigest()
                    if digest in page_hashes:
                        raise ValueError("repeated page")
                    page_hashes.add(digest)
                    data = json.loads(raw)
                    top_result = data.get("RESULT") if isinstance(data, dict) else None
                    if isinstance(top_result, dict) and top_result.get("CODE") == "INFO-200" and page == 0:
                        (run / f"{name}-{quarter}-{start}-{end}.json").write_bytes(raw)
                        entry["status"] = "targets_missing"
                        entry["reason"] = "source_no_data"
                        entry["complete_scan"] = True
                        break
                    obj = data.get(service, {}) if isinstance(data, dict) else {}
                    if not isinstance(obj, dict) or not isinstance(obj.get("RESULT"), dict) or obj["RESULT"].get("CODE") != "INFO-000":
                        raise ValueError("API result unavailable")
                    rows = obj.get("row")
                    total = obj.get("list_total_count")
                    if not isinstance(rows, list) or not rows or len(rows) > PAGE_SIZE or not isinstance(total, int) or total < start + len(rows) - 1:
                        raise ValueError("invalid page or total")
                    if any(not isinstance(row, dict) or row.get("STDR_YYQU_CD") != quarter for row in rows):
                        raise ValueError("unexpected period")
                    if "total" in entry and entry["total"] != total:
                        raise ValueError("total changed during paging")
                    entry["total"] = total
                    if len(rows) != min(PAGE_SIZE, total - start + 1):
                        raise ValueError("page size differs from expected count")
                    (run / f"{name}-{quarter}-{start}-{end}.json").write_bytes(raw)
                    for row in rows:
                        area = row.get("TRDAR_CD")
                        if area in AREAS and row.get("SVC_INDUTY_CD") == INDUSTRY:
                            if area in seen:
                                raise ValueError("duplicate target")
                            seen.add(area)
                    entry["matches"] = sorted(seen)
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
            except Exception:
                # Do not expose exception text: it may contain the API key.
                entry["error"] = "request_or_validation_failed"
    report = {"started_utc": stamp.isoformat(), "finished_utc": datetime.now(timezone.utc).isoformat(),
              "mode": "bounded_probe", "areas": AREAS, "industry": INDUSTRY,
              "page_size": PAGE_SIZE, "max_pages_per_quarter_source": FULL_MAX_PAGES if full_scan else MAX_PAGES,
              "full_scan_requested": full_scan, "actual_calls": total_calls,
              "max_calls": FULL_MAX_CALLS if full_scan else 4 * MAX_PAGES, "results": results}
    (run / "run.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return run, report


if __name__ == "__main__":
    if sys.argv[1:] not in (["--acknowledge-http"], ["--acknowledge-http", "--full-scan"]):
        print("HTTP exposes the API key in transit; pass --acknowledge-http, optionally followed by --full-scan.")
        sys.exit(2)
    try:
        key = getpass.getpass("Seoul API key (input hidden): ").strip()
        path, report = probe(key, ROOT / "data" / "raw" / "seoul-quarter-probes", full_scan="--full-scan" in sys.argv[1:])
    except (OSError, ValueError):
        print("Key format or local output directory is invalid.")
        sys.exit(1)
    print(f"Probe run: {path}")
    for item in report["results"]:
        print(f"{item['source']} {item['quarter']}: {item['status']} pages={item['pages']} matches={','.join(item['matches'])}")
    sys.exit(0 if all(item["status"] == "targets_found" for item in report["results"]) else 1)
