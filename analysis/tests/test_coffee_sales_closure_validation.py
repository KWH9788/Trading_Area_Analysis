import unittest

import pandas as pd

from analysis.src.coffee_sales_closure_validation import pair_sales_and_closures, summarize_pairs


class CoffeeSalesClosureValidationTests(unittest.TestCase):
    def test_medians_use_only_paired_rows_and_ties_stay_below(self):
        panel = pd.DataFrame(
            [
                ("20251", "a", 10, 10, 0),
                ("20251", "b", 20, 10, 0),
                ("20251", "c", 30, 10, 10),
                ("20251", "d", 200, 2, 50),
                ("20251", "e", 300, 10, 10),
                ("20252", "a", 55, 10, 10),
                ("20252", "b", 65, 10, 20),
            ], columns=["quarter", "area", "sales_won", "stores", "closure_pct"],
        ).assign(
            district="종로구", name="상권", transactions=1, closures=1, reference_polygon=False,
        ).set_index(["quarter", "area"])
        status = pd.DataFrame("표시 가능", index=panel.index, columns=["sales_won", "closure_pct"])
        status.loc[("20251", "e"), "closure_pct"] = "산식 대조 불일치"

        rows, paired = pair_sales_and_closures(panel, status, minimum_stores=10)
        self.assertEqual(rows.loc[("20251", "d"), "comparison_status"], "최소 점포 수 미달")
        self.assertEqual(rows.loc[("20251", "e"), "comparison_status"], "공표 폐업률 제외")
        self.assertEqual(paired.loc["20251", "sales_median_won"].tolist(), [20, 20, 20])
        self.assertEqual(paired.loc["20252", "closure_median_pct"].tolist(), [15, 15])
        self.assertEqual(summarize_pairs(paired).loc["20251"].tolist(), [2, 0, 0, 1])
