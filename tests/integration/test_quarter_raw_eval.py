import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("quarter_eval", Path(__file__).resolve().parents[2] / "evals/check_quarter_raw.py")
quarter_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(quarter_eval)


class QuarterlyRawEvaluationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        entries = []
        for source, service in quarter_eval.SOURCES.items():
            for quarter in quarter_eval.QUARTERS:
                row = {"STDR_YYQU_CD": quarter, "TRDAR_SE_CD": "D", "TRDAR_CD": "1", "SVC_INDUTY_CD": "A"}
                if source == "sales":
                    row.update(THSMON_SELNG_AMT=0, THSMON_SELNG_CO=1)
                else:
                    row.update(SIMILR_INDUTY_STOR_CO=1, STOR_CO=1, FRC_STOR_CO=0)
                entry = {"source": source, "quarter": quarter, "pages": 1, "total": 1,
                         "complete_scan": True, "status": "targets_found"}
                entries.append(entry)
                self.write(source, quarter, {service: {"RESULT": {"CODE": "INFO-000"},
                                                        "list_total_count": 1, "row": [row]}})
        (self.path / "run.json").write_text(json.dumps({"page_size": 2, "results": entries}), encoding="utf-8")

    def write(self, source, quarter, data):
        (self.path / f"{source}-{quarter}-1-2.json").write_text(json.dumps(data), encoding="utf-8")

    def test_valid_zero_is_counted_and_not_missing(self):
        result = quarter_eval.inspect(self.path)
        self.assertTrue(result["passed"])
        self.assertEqual(result["groups"][0]["zero_counts"]["THSMON_SELNG_AMT"], 1)

    def test_duplicate_missing_metric_and_wrong_quarter_are_detected(self):
        name = self.path / "sales-20251-1-2.json"
        page = json.loads(name.read_text(encoding="utf-8"))
        data = page[quarter_eval.SOURCES["sales"]]
        data["row"].append(dict(data["row"][0]))
        del data["row"][0]["THSMON_SELNG_AMT"]
        data["row"].append({"STDR_YYQU_CD": "20252"})
        self.write("sales", "20251", page)
        issues = quarter_eval.inspect(self.path)["groups"][0]["issues"]
        for key in ("duplicate_candidate_keys", "invalid_THSMON_SELNG_AMT", "wrong_quarter", "missing_or_invalid_key", "page_row_count_mismatch"):
            self.assertGreater(issues[key], 0)

    def test_incomplete_and_store_sum_mismatch_are_detected(self):
        manifest_path = self.path / "run.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["results"][2]["complete_scan"] = False
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        file = self.path / "stores-20251-1-2.json"
        page = json.loads(file.read_text(encoding="utf-8"))
        page[quarter_eval.SOURCES["stores"]]["row"][0]["STOR_CO"] = 5
        self.write("stores", "20251", page)
        issues = quarter_eval.inspect(self.path)["groups"][2]["issues"]
        self.assertEqual(issues["incomplete_scan"], 1)
        self.assertEqual(issues["store_sum_mismatch"], 1)

    def test_missing_page_and_duplicate_manifest_group_are_rejected(self):
        (self.path / "sales-20251-1-2.json").unlink()
        with self.assertRaises(FileNotFoundError):
            quarter_eval.inspect(self.path)
        manifest_path = self.path / "run.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["results"][0] = manifest["results"][1]
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaises(ValueError):
            quarter_eval.inspect(self.path)


if __name__ == "__main__":
    unittest.main()
