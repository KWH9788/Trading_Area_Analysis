import subprocess
import unittest
from unittest.mock import patch

import pandas as pd

from analysis.src.coffee_early_closure import classify, link_prior_indicators
from analysis.src.coffee_early_closure_db import load_team_inputs, prepare_snapshot


def fixture():
    region = {"quarter": "20222", "industry": "CS100010"}
    sales_name = "sales-2022.zip"
    store_name = "stores-2022.zip"
    permit_name = "food-2023.csv"
    cutoff = "2024-08-06"
    exactly_represented = 2**53 + 1
    snapshot = {
        "districts": [{"source_file": "districts.zip", "district_code": "01001", "district": "테스트구"}],
        "permits": [{"source_file": permit_name, "source_year": 2023, "opened": "2023-01-31",
                     "closed": None, "district": "테스트구", "dong": "테스트 동",
                     "stable_location": True, "status": "eligible"}],
        "sales": [
            {**region, "source_file": sales_name, "area": "01001001", "sales_name": "테스트동",
             "transactions": 0, "sales_won": exactly_represented},
            {**region, "source_file": sales_name, "area": "01001002", "sales_name": "두번째동",
             "transactions": None, "sales_won": None},
        ],
        "stores": [
            {**region, "source_file": store_name, "area": "01001001", "store_name": "테스트동",
             "stores": 10, "openings": 0, "closures": 1, "opening_pct": 0, "closure_pct": 10},
        ],
    }
    loaded_rows = {"districts.zip": 1, permit_name: 1, sales_name: 2, store_name: 1}
    snapshot["files"] = [
        {"filename": name, "sha256": str(i) * 64, "loaded_rows": rows}
        for i, (name, rows) in enumerate(loaded_rows.items(), start=1)
    ]
    snapshot["files"][1].update(observation_cutoff=cutoff, permit_diagnostics={
        "file_rows": 1, "coffee_rows": 1, "unique_permits": 1, "missing_id_rows": 0,
        "duplicate_extra_rows": 0, "ambiguous_dong_permits": 0,
    })
    spec = {
        "files": {entry["filename"]: {"sha256": entry["sha256"]} for entry in snapshot["files"]},
        "observation_cutoffs": {"2023": cutoff},
    }
    return snapshot, spec


class EarlyClosureDbTests(unittest.TestCase):
    def test_db_input_preserves_nulls_zeros_codes_and_large_integers(self):
        snapshot, spec = fixture()
        districts, inputs, indicators = prepare_snapshot(snapshot, spec, (2023,), (2023,))
        permits, diagnostics = inputs[2023]
        results = classify(permits, spec["observation_cutoffs"]["2023"], 12)
        linked = link_prior_indicators(results, indicators[2023])

        self.assertEqual(districts["01001"], "테스트구")
        self.assertEqual(diagnostics["unique_permits"], 1)
        self.assertEqual(list(diagnostics), [
            "file_rows", "coffee_rows", "missing_id_rows", "duplicate_extra_rows",
            "ambiguous_dong_permits", "unique_permits",
        ])
        self.assertFalse(linked.at[0, "early"])
        self.assertEqual(linked.at[0, "area"], "01001001")
        self.assertEqual(linked.at[0, "transactions"], 0)
        self.assertEqual(int(linked.at[0, "sales_won"]), 2**53 + 1)
        self.assertEqual(linked.at[0, "closure_pct"], 10)
        self.assertTrue(pd.isna(indicators[2023].set_index("area").at["01001002", "sales_won"]))

    def test_rejects_inconsistent_snapshot_metadata(self):
        for index, key, value in (
            (0, "sha256", "0" * 64),
            (0, "loaded_rows", 2),
            (1, "observation_cutoff", "2024-08-07"),
            (1, "permit_diagnostics", {"unique_permits": 2}),
        ):
            with self.subTest(key=key):
                snapshot, spec = fixture()
                snapshot["files"][index][key] = value
                with self.assertRaises(ValueError):
                    prepare_snapshot(snapshot, spec, (2023,), (2023,))

    def test_reports_ssh_failure(self):
        error = subprocess.CalledProcessError(255, ["ssh"], stderr=b"Permission denied (publickey).")
        with patch("analysis.src.coffee_early_closure_db.subprocess.run", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "Permission denied"):
                load_team_inputs({}, (2023,), (2023,))
