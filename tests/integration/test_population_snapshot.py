import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from scripts.collect_population_snapshot import collect


def response(area="POI009", low="0", high="100"):
    return json.dumps({"RESULT": {"RESULT.CODE": "INFO-000"}, "CITYDATA": {"AREA_CD": area,
        "LIVE_PPLTN_STTS": [{"AREA_CD": area, "PPLTN_TIME": "2025-01-01 12:40",
                             "AREA_PPLTN_MIN": low, "AREA_PPLTN_MAX": high}]}}).encode()


class PopulationSnapshotTests(unittest.TestCase):
    def test_success_and_no_key_in_saved_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            run, report = collect("privatekey123", Path(tmp), lambda url, timeout: io.BytesIO(response()))
            self.assertEqual(report["status"], "success")
            self.assertEqual(report["actual_calls"], 1)
            self.assertIn("collected_utc", report)
            for file in run.iterdir():
                self.assertNotIn(b"privatekey123", file.read_bytes())

    def test_retry_once_but_never_retry_429(self):
        calls = []
        def transient(url, timeout):
            calls.append(1)
            if len(calls) == 1:
                raise TimeoutError()
            return io.BytesIO(response())
        with tempfile.TemporaryDirectory() as tmp:
            _, report = collect("privatekey123", Path(tmp), transient, lambda seconds: None)
            self.assertEqual((report["status"], report["actual_calls"], report["retry_count"]), ("success", 2, 1))
        def limited(url, timeout):
            raise HTTPError(url, 429, "limit", {}, None)
        with tempfile.TemporaryDirectory() as tmp:
            _, report = collect("privatekey123", Path(tmp), limited, lambda seconds: self.fail("unexpected retry"))
            self.assertEqual((report["status"], report["actual_calls"], report["error"]), ("failed", 1, "http_429"))

    def test_missing_mismatch_and_key_in_response_are_not_saved(self):
        for raw in (response("POI109"), response(low=None), response(low="101", high="100"), b'privatekey123'):
            with tempfile.TemporaryDirectory() as tmp:
                run, report = collect("privatekey123", Path(tmp), lambda url, timeout: io.BytesIO(raw))
                self.assertEqual(report["status"], "failed")
                self.assertFalse((run / "population.json").exists())
                self.assertNotIn(b"privatekey123", (run / "run.json").read_bytes())

    def test_interruption_preserves_status_and_call_count(self):
        def interrupted(url, timeout):
            raise KeyboardInterrupt()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(KeyboardInterrupt):
                collect("privatekey123", Path(tmp), interrupted)
            report = json.loads((next(Path(tmp).iterdir()) / "run.json").read_text(encoding="utf-8"))
            self.assertEqual((report["status"], report["actual_calls"]), ("interrupted", 1))


if __name__ == "__main__":
    unittest.main()
