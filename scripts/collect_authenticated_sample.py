"""Fetch small authenticated Seoul API responses after explicit HTTP acknowledgement."""
import getpass
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent
SOURCES = {
    "sales": ("VwsmTrdarSelngQq", "1/1"),
    "stores": ("VwsmTrdarStorQq", "1/1"),
    "population": ("citydata", "1/1/POI009"),
}


def collect(key, output_root, opener=urlopen):
    if not re.fullmatch(r"[A-Za-z0-9]+", key) or key == "sample":
        raise ValueError("Invalid private API key")
    started = datetime.now(timezone.utc)
    run = output_root / (started.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8])
    run.mkdir(parents=True, exist_ok=False)
    results = {}
    for name, (service, query) in SOURCES.items():
        entry = {"source": service, "query": query, "status": "failed"}
        results[name] = entry
        try:
            url = f"http://openapi.seoul.go.kr:8088/{quote(key, safe='')}/json/{service}/{query}/"
            with opener(url, timeout=15) as response:
                raw = response.read()
            # Do not write any response that contains the supplied secret.
            if key.encode("utf-8") in raw:
                entry["error"] = "response_contains_key"
                continue
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                raise ValueError("Invalid response")
            container = payload.get(service, payload) if name != "population" else payload
            if not isinstance(container, dict) or not isinstance(container.get("RESULT"), dict):
                raise ValueError("Invalid result")
            result = container["RESULT"]
            code = result.get("CODE", result.get("RESULT.CODE"))
            if code != "INFO-000":
                # Service-provided messages may include request details.
                entry["error"] = "api_error"
                continue
            if name == "population":
                city = payload.get("CITYDATA")
                if not isinstance(city, dict) or city.get("AREA_CD") != "POI009" or not isinstance(city.get("LIVE_PPLTN_STTS"), list) or not city["LIVE_PPLTN_STTS"]:
                    entry["error"] = "unexpected_place_or_missing_population"
                    continue
                entry["records"] = len(city["LIVE_PPLTN_STTS"])
            else:
                rows = container.get("row")
                if not isinstance(rows, list) or not rows:
                    entry["error"] = "missing_rows"
                    continue
                entry["records"] = len(rows)
            (run / f"{name}.json").write_bytes(raw)
            entry["status"] = "success"
        except Exception:
            # Exceptions may contain the URL and key; never log their details.
            entry["error"] = "request_or_response_failed"
    report = {"started_utc": started.isoformat(), "finished_utc": datetime.now(timezone.utc).isoformat(),
              "mode": "authenticated_http", "sources": results}
    (run / "run.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return run, report


def main(args):
    if args != ["--acknowledge-http"]:
        print("HTTP sends the API key without transport encryption. Pass --acknowledge-http to accept this risk.")
        return 2
    try:
        key = getpass.getpass("Seoul API key (input hidden): ").strip()
        path, report = collect(key, ROOT / "data" / "raw" / "seoul-authenticated-samples")
    except ValueError:
        print("Key format rejected before any request. Copy the issued key only, without quotes or URL.")
        return 1
    except OSError:
        print("Unable to create or write the local output directory. Check folder permissions and disk space.")
        return 1
    print(f"Sample run: {path}")
    for name, entry in report["sources"].items():
        print(f"{name}: {entry['status']} {entry.get('error', '')}")
    return 0 if all(entry["status"] == "success" for entry in report["sources"].values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
