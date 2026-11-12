import io
import json
import tempfile
import unittest
from pathlib import Path

from scripts.collect_public_samples import collect


class SampleCollectionTest(unittest.TestCase):
    def test_failure_is_recorded_without_hiding_other_successes(self):
        def opener(url, timeout):
            if "VwsmTrdarSelngQq" in url:
                payload = {"RESULT": {"CODE": "ERROR-335"}}
            elif "VwsmTrdarStorQq" in url:
                payload = {"VwsmTrdarStorQq": {"RESULT": {"CODE": "INFO-000"}, "row": [{"TRDAR_CD": "1"}]}}
            else:
                payload = {"RESULT": {"RESULT.CODE": "INFO-000"}, "CITYDATA": {"AREA_CD": "POI009", "LIVE_PPLTN_STTS": [{}]}}
            return io.BytesIO(json.dumps(payload).encode())

        with tempfile.TemporaryDirectory() as tmp:
            run, report = collect(Path(tmp), opener)
            self.assertEqual(report["sources"]["sales"]["status"], "failed")
            self.assertEqual(report["sources"]["stores"]["status"], "success")
            self.assertEqual(report["sources"]["population"]["status"], "success")
            self.assertFalse((run / "sales.json").exists())
            self.assertTrue((run / "stores.json").exists())
            self.assertEqual(json.loads((run / "run.json").read_text(encoding="utf-8")), report)

    def test_wrong_population_place_is_rejected(self):
        def opener(url, timeout):
            if "citydata" in url:
                return io.BytesIO(json.dumps({"RESULT": {"RESULT.CODE": "INFO-000"}, "CITYDATA": {"AREA_CD": "wrong", "LIVE_PPLTN_STTS": [{}]}}).encode())
            raise TimeoutError()

        with tempfile.TemporaryDirectory() as tmp:
            run, report = collect(Path(tmp), opener)
            self.assertEqual(report["sources"]["population"]["status"], "failed")
            self.assertFalse((run / "population.json").exists())
            self.assertEqual(report["sources"]["sales"]["error"], "TimeoutError")

    def test_malformed_structures_do_not_abort_other_sources(self):
        def opener(url, timeout):
            if "VwsmTrdarSelngQq" in url:
                return io.BytesIO(b'[]')
            if "VwsmTrdarStorQq" in url:
                return io.BytesIO(b'{"VwsmTrdarStorQq":{"RESULT":null}}')
            return io.BytesIO(b'{"RESULT":{"RESULT.CODE":"INFO-000"},"CITYDATA":{"AREA_CD":"POI009","LIVE_PPLTN_STTS":{"bad":1}}}')

        with tempfile.TemporaryDirectory() as tmp:
            run, report = collect(Path(tmp), opener)
            self.assertEqual([report["sources"][x]["status"] for x in ("sales", "stores", "population")], ["failed"] * 3)
            self.assertTrue((run / "run.json").exists())
            self.assertEqual(report["sources"]["sales"]["error"], "ValueError")
            self.assertEqual(report["sources"]["stores"]["error"], "ValueError")
            self.assertFalse((run / "population.json").exists())


if __name__ == "__main__":
    unittest.main()
