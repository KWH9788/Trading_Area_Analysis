"""Check one saved full quarterly probe without modifying its raw pages."""

import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

SOURCES = {"sales": "VwsmTrdarSelngQq", "stores": "VwsmTrdarStorQq"}
QUARTERS = ("20251", "20252")
KEYS = ("STDR_YYQU_CD", "TRDAR_SE_CD", "TRDAR_CD", "SVC_INDUTY_CD")
METRICS = {
    "sales": ("THSMON_SELNG_AMT", "THSMON_SELNG_CO"),
    "stores": ("SIMILR_INDUTY_STOR_CO", "STOR_CO", "FRC_STOR_CO"),
}


def valid_number(value):
    return (not isinstance(value, bool) and isinstance(value, (int, float))
            and math.isfinite(value) and value >= 0 and value == int(value))


def inspect_group(directory, source, quarter, entry, page_size, on_row=None):
    counts = Counter()
    issues = Counter()
    zeros = Counter()
    totals = set()
    pages = entry.get("pages", 0)
    if not isinstance(pages, int) or isinstance(pages, bool) or pages < 1:
        raise ValueError("invalid page count")
    if entry.get("complete_scan") is not True or entry.get("status") != "targets_found":
        issues["incomplete_scan"] += 1
    expected_files = set()
    rows_read = 0
    pages_hash = hashlib.sha256()
    for index in range(pages):
        start = index * page_size + 1
        filename = f"{source}-{quarter}-{start}-{start + page_size - 1}.json"
        expected_files.add(filename)
        page_bytes = (directory / filename).read_bytes()
        pages_hash.update(filename.encode("utf-8") + b"\0" + hashlib.sha256(page_bytes).digest())
        page = json.loads(page_bytes)
        data = page[SOURCES[source]]
        if data["RESULT"]["CODE"] != "INFO-000":
            issues["non_success_response"] += 1
        total = data["list_total_count"]
        if not isinstance(total, int) or isinstance(total, bool) or total < 0:
            raise ValueError("invalid source total")
        totals.add(total)
        rows = data["row"]
        if not isinstance(rows, list):
            raise ValueError("invalid row list")
        if len(rows) != max(0, min(page_size, total - start + 1)):
            issues["page_row_count_mismatch"] += 1
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("invalid row")
            rows_read += 1
            key = tuple(row.get(k) for k in KEYS)
            if any(not isinstance(v, str) or not v.strip() for v in key):
                issues["missing_or_invalid_key"] += 1
            else:
                counts[key] += 1
            if row.get("STDR_YYQU_CD") != quarter:
                issues["wrong_quarter"] += 1
            for metric in METRICS[source]:
                value = row.get(metric)
                if not valid_number(value):
                    issues[f"invalid_{metric}"] += 1
                elif value == 0:
                    zeros[metric] += 1
            if source == "stores" and all(valid_number(row.get(k)) for k in METRICS[source]):
                if row["SIMILR_INDUTY_STOR_CO"] != row["STOR_CO"] + row["FRC_STOR_CO"]:
                    issues["store_sum_mismatch"] += 1
            if on_row is not None:
                on_row(source, quarter, row)
    actual_files = {f.name for f in directory.glob(f"{source}-{quarter}-*.json")}
    issues["unexpected_page_files"] = len(actual_files - expected_files)
    issues["duplicate_candidate_keys"] = sum(n - 1 for n in counts.values() if n > 1)
    if len(totals) != 1 or rows_read != entry.get("total") or totals != {entry.get("total")}:
        issues["total_mismatch"] += 1
    if len(totals) == 1 and pages != (next(iter(totals)) + page_size - 1) // page_size:
        issues["page_count_mismatch"] += 1
    return {"source": source, "quarter": quarter, "pages": pages,
            "rows": rows_read, "source_totals": sorted(totals), "pages_sha256": pages_hash.hexdigest(),
            "zero_counts": dict(zeros), "issues": {k: v for k, v in issues.items() if v}}


def inspect(directory, on_row=None):
    manifest_bytes = (directory / "run.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    page_size = manifest["page_size"]
    if not isinstance(page_size, int) or isinstance(page_size, bool) or page_size < 1:
        raise ValueError("invalid page size")
    entries = manifest["results"]
    expected = {(s, q) for s in SOURCES for q in QUARTERS}
    lookup = {(item["source"], item["quarter"]): item for item in entries}
    if len(entries) != len(expected) or set(lookup) != expected:
        raise ValueError("missing, duplicate or unexpected source/quarter")
    groups = [inspect_group(directory, s, q, lookup[s, q], page_size, on_row)
              for s in SOURCES for q in QUARTERS]
    return {"run_id": directory.name, "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
            "candidate_key": list(KEYS), "groups": groups,
            "passed": all(not group["issues"] for group in groups),
            "limitations": ["Candidate key uniqueness is not an official guarantee.",
                            "Counts cannot prove source completeness or stable pagination."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe_dir", type=Path)
    args = parser.parse_args()
    try:
        result = inspect(args.probe_dir)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"passed": False, "error": type(exc).__name__}))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
