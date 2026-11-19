import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from analysis.src import d5_inputs as inputs


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(data).encode()
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


class LoaderTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.manifest = self.root / "version.json"
        manifest_patch = patch.object(inputs, "MANIFEST", self.manifest)
        manifest_patch.start()
        self.addCleanup(manifest_patch.stop)

    def test_quarterly_filters_preserve_types_zero_and_inapplicable_fields(self):
        directory = self.root / "seoul-quarter-probes" / "synthetic"
        results, hashes = [], []
        for source, service in inputs.SOURCES.items():
            for quarter in inputs.QUARTERS:
                values = (0, 2) if source == "sales" else (3, 2, 1)
                rows = [
                    {"STDR_YYQU_CD": quarter, "TRDAR_SE_CD": "A", "TRDAR_CD": area,
                     "SVC_INDUTY_CD": inputs.INDUSTRY, **dict(zip(inputs.METRICS[source], values))}
                    for area in inputs.AREAS
                ]
                name = f"{source}-{quarter}-1-2.json"
                sha = write_json(directory / name, {service: {
                    "RESULT": {"CODE": "INFO-000"}, "list_total_count": 2, "row": rows,
                }})
                hashes.append(hashlib.sha256(name.encode() + b"\0" + bytes.fromhex(sha)).hexdigest())
                results.append({"source": source, "quarter": quarter, "pages": 1, "total": 2,
                                "complete_scan": True, "status": "targets_found"})
        sha = write_json(directory / "run.json", {"page_size": 2, "results": results})
        write_json(self.manifest, {"version": inputs.VERSION, "quarterly": {
            "run": "synthetic", "manifest_sha256": sha, "pages_sha256": hashes,
            "quarters": list(inputs.QUARTERS), "stored_rows": 8,
        }})
        frame = inputs.load_quarterly(raw_root=self.root, quarter="20252",
                                      industry_code=inputs.INDUSTRY, area_code=inputs.AREAS[0])
        self.assertEqual(list(frame["source"]), ["sales", "stores"])
        self.assertEqual(frame.attrs, {"input_rows": 8, "input_version": inputs.VERSION})
        self.assertEqual(str(frame["quarter"].dtype), "string")
        self.assertEqual(str(frame["THSMON_SELNG_AMT"].dtype), "Int64")
        self.assertEqual(frame["THSMON_SELNG_AMT"].iloc[0], 0)
        self.assertTrue(frame["THSMON_SELNG_AMT"].isna().iloc[1])
        self.assertTrue(inputs.load_quarterly(raw_root=self.root, industry_code="unknown").empty)
        with (directory / "sales-20251-1-2.json").open("ab") as page:
            page.write(b" ")
        with self.assertRaisesRegex(inputs.InputError, "D4"):
            inputs.load_quarterly(raw_root=self.root)

    def test_population_period_location_and_access_failures(self):
        directory = self.root / "population" / "synthetic"
        run_hash = write_json(directory / "run.json", {
            "mode": "population_snapshot", "collected_utc": "2026-01-01T12:30:00Z",
        })
        raw_hash = write_json(directory / "population.json", {
            "CITYDATA": {"LIVE_PPLTN_STTS": [{"AREA_CD": "POI009", "PPLTN_TIME": "2026-01-01 21:00",
                                            "AREA_PPLTN_MIN": "0", "AREA_PPLTN_MAX": "12"}]},
        })
        write_json(self.manifest, {"version": inputs.VERSION, "population": [{
            "folder": "population", "run": "synthetic", "area_code": "POI009",
            "observed_at": "2026-01-01T21:00:00+09:00", "raw_sha256": raw_hash, "manifest_sha256": run_hash,
        }]})
        frame = inputs.load_population(raw_root=self.root, area_code="POI009",
                                       start="2026-01-01T12:00:00Z", end="2026-01-01T21:01:00+09:00")
        self.assertEqual(len(frame), 1)
        self.assertEqual(str(frame["observed_at"].dt.tz), "UTC")
        self.assertEqual(frame["population_min"].iloc[0], 0)
        self.assertTrue(inputs.load_population(raw_root=self.root, end="2026-01-01T12:00:00Z").empty)
        self.assertTrue(inputs.load_population(raw_root=self.root, area_code="unknown").empty)
        with self.assertRaisesRegex(inputs.InputError, "시간대"):
            inputs.load_population(raw_root=self.root, start="2026-01-01")
        with self.assertRaisesRegex(inputs.InputError, "d4-input-v1"):
            inputs.load_population(raw_root=self.root, version="unknown")
        with self.assertRaisesRegex(inputs.InputError, "읽기 권한"):
            inputs.load_population(raw_root=self.root / "missing")
        write_json(directory / "population.json", {})
        with self.assertRaisesRegex(inputs.InputError, "해시"):
            inputs.load_population(raw_root=self.root)
