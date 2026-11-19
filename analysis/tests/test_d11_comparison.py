import csv
import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import pandas as pd

from analysis.src.d11_comparison import AREAS, FIELDS, INDUSTRY, QUARTERS, VERSION, build_tables, load_comparison
from evals.check_d7_quarter import KEYS, SALES_COLUMNS


def fixture():
    rows = []
    for area, name in zip(AREAS, ("독립문역 1번", "세검정초등학교")):
        for quarter, sale, transactions in zip(QUARTERS, (10, 20, 0, 30), (5, 10, 0, 15)):
            rows.append(dict(area_code=area, area_name=name, quarter=quarter, industry_code=INDUSTRY,
                             sales_won=sale, transactions=transactions, total_stores=5,
                             general_stores=3, franchise_stores=2))
    return pd.DataFrame(rows).astype({name: "Int64" for source in FIELDS.values() for name in source})


class ComparisonTests(unittest.TestCase):
    def test_changes_zero_denominators_and_groups_preserve_original_values(self):
        frame = fixture().iloc[::-1].reset_index(drop=True)
        # A genuine zero stock has an undefined share, rather than a zero share.
        mask = frame.area_code.eq(AREAS[0]) & frame.quarter.eq("20253")
        frame.loc[mask, ["total_stores", "general_stores", "franchise_stores"]] = 0
        before = frame.copy(deep=True)
        tables = build_tables(frame)
        values = tables["quarterly"].set_index(["area_code", "quarter"])
        for area in AREAS:
            self.assertTrue(pd.isna(values.loc[(area, "20251"), "sales_won_change_pct"]))
            self.assertEqual(values.loc[(area, "20251"), "sales_won_change_basis"], "no_previous_quarter")
            self.assertEqual(values.loc[(area, "20252"), "sales_won_change"], 10)
            self.assertEqual(values.loc[(area, "20252"), "sales_won_change_pct"], 100)
            self.assertEqual(values.loc[(area, "20253"), "sales_won_change_pct"], -100)
            self.assertTrue(pd.isna(values.loc[(area, "20254"), "sales_won_change_pct"]))
            self.assertEqual(values.loc[(area, "20254"), "sales_won_change_basis"], "previous_zero")
            self.assertEqual(values.loc[(area, "20254"), "sales_won_change"], 30)
        self.assertEqual(values.loc[(AREAS[0], "20252"), "franchise_share_pct"], 40)
        self.assertTrue(pd.isna(values.loc[(AREAS[0], "20253"), "franchise_share_pct"]))
        self.assertEqual(values.loc[(AREAS[0], "20253"), "franchise_share_basis"], "zero_total")
        self.assertEqual(values.loc[(AREAS[0], "20253"), "sales_won"], 0)
        self.assertEqual(len(tables["change_directions"]), 6)
        self.assertTrue(tables["change_directions"].same_direction.all())
        self.assertEqual(set(tables["descriptive"].n_quarters), {4})
        self.assertEqual(tables["descriptive"].iloc[0]["median"], 15)
        pd.testing.assert_frame_equal(frame, before)

    def test_comparison_does_not_force_sales_and_transaction_directions_to_match(self):
        frame = fixture()
        mask = frame.area_code.eq(AREAS[1]) & frame.quarter.eq("20254")
        frame.loc[mask, "sales_won"] = 40
        frame.loc[mask, "transactions"] = 12
        gaps = build_tables(frame)["within_quarter"].set_index("quarter")
        self.assertEqual(gaps.loc["20254", "sales_won_a_minus_b"], -10)
        self.assertEqual(gaps.loc["20254", "transactions_a_minus_b"], 3)
        self.assertFalse(gaps.loc["20254", "sales_transactions_same_direction"])
        self.assertTrue(gaps.loc["20251", "sales_transactions_same_direction"])

    def test_rejects_missing_duplicate_incompatible_or_invalid_inputs(self):
        frame = fixture()
        cases = [frame.iloc[1:], pd.concat([frame.iloc[:-1], frame.iloc[:1]], ignore_index=True),
                 frame.drop(columns="sales_won")]
        for column, value in (("sales_won", pd.NA), ("sales_won", -1), ("total_stores", 99), ("industry_code", "XX000000")):
            changed = frame.copy()
            changed.loc[0, column] = value
            cases.append(changed)
        cases.append(frame.astype({"sales_won": "Float64"}))
        for changed in cases:
            with self.subTest(columns=list(changed.columns)), self.assertRaises(ValueError):
                build_tables(changed)

    def test_loader_checks_archive_hashes_and_returns_eight_matched_observations(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            frame = fixture()
            manifest = {"version": VERSION, "quarters": list(QUARTERS), "areas": dict(zip(AREAS, ("독립문역 1번", "세검정초등학교"))),
                        "industry": INDUSTRY, "area_type": "A", "sources": {}}
            for source, fields in FIELDS.items():
                columns = SALES_COLUMNS if source == "sales" else {field: field.lower() for field in (*KEYS, "TRDAR_CD_NM", *fields.values())}
                stream = io.StringIO(newline="")
                writer = csv.writer(stream)
                writer.writerow(columns.values())
                for row in frame.to_dict("records"):
                    raw = {"STDR_YYQU_CD": row["quarter"], "TRDAR_SE_CD": "A", "TRDAR_CD": row["area_code"],
                           "SVC_INDUTY_CD": INDUSTRY, "TRDAR_CD_NM": row["area_name"],
                           **{field: row[name] for name, field in fields.items()}}
                    writer.writerow([raw[field] for field in columns])
                archive = directory / f"{source}.zip"
                with ZipFile(archive, "w") as zipped:
                    zipped.writestr("input.csv", stream.getvalue().encode("cp949"))
                manifest["sources"][source] = {"archive": archive.name, "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
                                                "downloaded_at": "2026-01-01T00:00:00Z", "rows": dict.fromkeys(QUARTERS, 2)}
            manifest_path = directory / "manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            result = load_comparison(directory, manifest_path=manifest_path)
            pd.testing.assert_frame_equal(result, frame)
            self.assertEqual(result.attrs["input_version"], VERSION)
            self.assertEqual(result.attrs["source_checks"]["sales"]["selected"], 8)
            with (directory / "sales.zip").open("ab") as archive:
                archive.write(b"changed")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                load_comparison(directory, manifest_path=manifest_path)


if __name__ == "__main__":
    unittest.main()
