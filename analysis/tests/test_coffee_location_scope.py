import unittest

import pandas as pd

from analysis.src.coffee_location_scope import audit_coverage, audit_indicators


class CoffeeLocationScopeTests(unittest.TestCase):
    def test_closure_rate_exclusions_keep_counts_and_table_coverage(self):
        rows = [
            ("valid", 4, 0, 0, True),
            ("table-only", 8, 1, 13, False),
            ("zero-denominator", 0, 1, 0, True),
            ("over-100", 1, 2, 200, True),
            ("rounding-mismatch", 31, 2, 7, True),
            ("missing-rate", 4, 1, None, True),
        ]
        panel = pd.DataFrame(rows, columns=["area", "stores", "closures", "closure_pct", "reference_polygon"])
        panel = panel.assign(
            quarter="20254", name="상권", sales_name="상권", store_name="상권",
            sales_won=100, transactions=2, openings=0, opening_pct=0,
        ).set_index(["quarter", "area"]).convert_dtypes()

        status = audit_indicators(panel)
        self.assertEqual(list(status.closure_pct), [
            "표시 가능", "표시 가능", "분모 0", "100% 초과", "산식 대조 불일치", "원본 값 결측",
        ])
        self.assertTrue(status.closures.eq("표시 가능").all())
        self.assertEqual(panel.at[("20254", "over-100"), "closure_pct"], 200)
        coverage = audit_coverage(panel, status).loc["20254"]
        self.assertEqual(coverage.sales_closure_table, 2)
        self.assertEqual(coverage.sales_closure_map, 1)
