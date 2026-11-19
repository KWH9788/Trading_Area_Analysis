"""Measure the local dashboard APIs without invoking collection or changing data."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPException
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import time
from urllib.parse import urlsplit

ENDPOINTS = {
    "comparison": "/api/comparison?quarter=20254&industry=CS100010&area=3110002&area=3110003",
    "population": "/api/population?place=POI009",
}


def nonnegative(value):
    return type(value) is int and value >= 0


def local_address(value):
    parsed = urlsplit(value)
    if (parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost", "::1")
            or parsed.username or parsed.password or parsed.path not in ("", "/")
            or parsed.query or parsed.fragment):
        raise ValueError("Use a loopback HTTP origin without credentials, path or query")
    return parsed.hostname, parsed.port or 80


def request(address, name, timeout):
    start = time.perf_counter()
    status = "network_error"
    valid = False
    connection = HTTPConnection(*address, timeout=timeout)
    try:
        connection.request("GET", ENDPOINTS[name])
        response = connection.getresponse()
        status = str(response.status)
        payload = json.loads(response.read())
        if isinstance(payload, dict) and response.status == 200:
            if name == "comparison":
                candidates = payload.get("candidates", [])
                valid = (payload.get("status") == "ok" and payload.get("inputVersion") == "d7-quarter-input-v1"
                         and payload.get("quarter") == "20254" and payload.get("industryCode") == "CS100010"
                         and [item.get("areaCode") for item in candidates] == ["3110002", "3110003"]
                         and all(item.get("status") == "ok"
                                 and all(nonnegative(item.get("sales", {}).get(field)) for field in ("amountWon", "transactions"))
                                 and all(nonnegative(item.get("stores", {}).get(field)) for field in ("total", "general", "franchise"))
                                 for item in candidates))
            else:
                observation = payload.get("observation") or {}
                valid = (payload.get("placeCode") == "POI009"
                         and payload.get("status") in ("within_window", "stale")
                         and isinstance(observation.get("observedAt"), str)
                         and nonnegative(observation.get("min")) and nonnegative(observation.get("max"))
                         and observation["min"] <= observation["max"])
    except (OSError, HTTPException, ValueError, TypeError, AttributeError):
        pass
    finally:
        connection.close()
    return {"ms": (time.perf_counter() - start) * 1000, "http": status, "valid": valid}


def measure(address, name, requests, warmup, concurrency, timeout):
    warmup_failures = sum(not request(address, name, timeout)["valid"] for _ in range(warmup))
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        samples = list(pool.map(lambda _: request(address, name, timeout), range(requests)))
    elapsed = time.perf_counter() - start
    times = sorted(sample["ms"] for sample in samples)
    failures = sum(not sample["valid"] for sample in samples)
    return {"endpoint": name, "requests": requests, "warmup": warmup, "warmup_failures": warmup_failures,
            "concurrency": concurrency, "timeout_seconds": timeout, "elapsed_seconds": elapsed,
            "requests_per_second": requests / elapsed, "failures": failures, "error_rate": failures / requests,
            "http_counts": dict(Counter(sample["http"] for sample in samples)),
            "latency_ms": {"p50": times[math.ceil(len(times) * .50) - 1],
                           "p95": times[math.ceil(len(times) * .95) - 1], "max": times[-1]},
            "samples": samples}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    parser.add_argument("--requests", type=int, default=100, help="Measured requests per endpoint")
    parser.add_argument("--warmup", type=int, default=10, help="Unmeasured requests per endpoint")
    parser.add_argument("--concurrency", type=int, choices=(1, 4), default=1)
    parser.add_argument("--timeout", type=float, default=5)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        address = local_address(args.base_url)
    except ValueError as error:
        parser.error(str(error))
    if not (1 <= args.requests <= 10000 and 0 <= args.warmup <= 100 and 0 < args.timeout <= 60):
        parser.error("Use 1..10000 requests, 0..100 warmup requests and 0 < timeout <= 60 seconds")
    root = Path(__file__).resolve().parents[1]
    report = {"started_utc": datetime.now(timezone.utc).isoformat(), "base_url": args.base_url,
              "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
              "working_tree_dirty": bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=root)),
              "benchmark_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "system": platform.platform(), "python": platform.python_version(),
              "logical_cpus": os.cpu_count(),
              "connection_mode": "new TCP connection per request; no client cache",
              "results": [measure(address, name, args.requests, args.warmup, args.concurrency, args.timeout)
                          for name in ENDPOINTS]}
    report["passed"] = all(row["failures"] == row["warmup_failures"] == 0 for row in report["results"])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for row in report["results"]:
        print(f"{row['endpoint']}: p95={row['latency_ms']['p95']:.2f} ms "
              f"errors={row['failures']}/{row['requests']} warmup_errors={row['warmup_failures']}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
