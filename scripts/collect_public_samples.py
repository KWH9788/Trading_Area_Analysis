"""Fetch public Seoul API samples without accepting or transmitting private keys."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent
SOURCES = {
    "sales": ("VwsmTrdarSelngQq", "1/5"),
    "stores": ("VwsmTrdarStorQq", "1/5"),
    "population": ("citydata", "1/5/POI009"),
}
BASE = "http://openapi.seoul.go.kr:8088/sample/json"


def collect(output_root, opener=urlopen):
    started = datetime.now(timezone.utc)
    run = output_root / (started.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8])
    run.mkdir(parents=True, exist_ok=False)
    results = {}
    for name, (service, query) in SOURCES.items():
        entry = {"source": service, "query": query, "status": "failed"}
        results[name] = entry
        try:
            with opener(f"{BASE}/{service}/{query}/", timeout=15) as response:
                raw = response.read()
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                raise ValueError("response must be an object")
            container = payload.get(service, payload) if service != "citydata" else payload
            if not isinstance(container, dict):
                raise ValueError("service result must be an object")
            result = container.get("RESULT", {})
            if not isinstance(result, dict):
                raise ValueError("result must be an object")
            code = result.get("CODE", result.get("RESULT.CODE"))
            if code != "INFO-000":
                entry["error"] = f"API result {code or 'missing'}"
                continue
            if name == "population":
                data = payload.get("CITYDATA", {})
                if not isinstance(data, dict):
                    raise ValueError("city result must be an object")
                observations = data.get("LIVE_PPLTN_STTS")
                if data.get("AREA_CD") != "POI009" or not isinstance(observations, list) or not observations:
                    entry["error"] = "unexpected sample place or missing population"
                    continue
                entry["records"] = len(observations)
            else:
                rows = container.get("row")
                if not isinstance(rows, list) or not rows:
                    entry["error"] = "missing rows"
                    continue
                entry["records"] = len(rows)
            (run / f"{name}.json").write_bytes(raw)
            entry["status"] = "success"
        except (HTTPError, URLError, TimeoutError, OSError, ValueError, TypeError) as exc:
            entry["error"] = type(exc).__name__
    report = {"started_utc": started.isoformat(), "finished_utc": datetime.now(timezone.utc).isoformat(),
              "mode": "public_sample_only", "sources": results}
    (run / "run.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return run, report


if __name__ == "__main__":
    path, summary = collect(ROOT / "data" / "raw" / "seoul-public-samples")
    print(f"Sample run: {path}")
    for name, value in summary["sources"].items():
        print(f"{name}: {value['status']} {value.get('error', '')}")
    sys.exit(0 if all(x["status"] == "success" for x in summary["sources"].values()) else 1)
