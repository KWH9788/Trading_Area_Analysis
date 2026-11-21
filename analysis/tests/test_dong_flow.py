import unittest

import numpy as np
import pandas as pd

from analysis.src.dong_flow import (
    hourly_panel,
    population_summary,
    quarter_coverage,
    quarterly_metrics,
    target_columns,
)


def sample():
    days = pd.to_datetime(["2026-09-05", "2026-09-06", "2026-09-12"])
    rows = []
    for date, value in zip(days, [20.0, 10.0, 30.0]):
        for hour in (14, 15, 16, 17):
            rows.append({"date": date, "hour": hour, "dong_code": "11110515",
                         "target": value if hour < 17 else 999,
                         "total": value * 2 if hour < 17 else 999})
    return pd.DataFrame(rows), days


class DongFlowTests(unittest.TestCase):
    def test_equal_weekday_weights_and_excluded_end_hour(self):
        rows, days = sample()
        daily, weekdays, combined = population_summary(
            hourly_panel(rows, "11110515", days), [5, 6], 14, 17
        )
        assert daily["target"].tolist() == [20, 10, 30]
        assert weekdays["valid_days"].tolist() == [2, 1]
        assert combined["target"] == 17.5
        assert combined["total"] == 35
        assert combined["share_pct"] == 50

    def assert_incomplete_day(self, missing_source_row):
        rows, days = sample()
        missing = rows["date"].eq(days[0]) & rows["hour"].eq(15)
        if missing_source_row:
            rows = rows.loc[~missing]
        else:
            rows.loc[missing, "target"] = np.nan
        daily, weekdays, combined = population_summary(
            hourly_panel(rows, "11110515", days), [5, 6], 14, 17
        )
        assert np.isnan(daily.at[days[0], "target"])
        assert weekdays["valid_days"].tolist() == [1, 1]
        assert weekdays["expected_days"].tolist() == [2, 1]
        assert combined["target"] == 20

    def test_missing_source_row_excludes_whole_day(self):
        self.assert_incomplete_day(missing_source_row=True)

    def test_missing_cross_field_excludes_whole_day(self):
        self.assert_incomplete_day(missing_source_row=False)

    def test_no_valid_day_for_one_selected_weekday(self):
        rows, days = sample()
        rows = rows.loc[rows["date"].ne(days[1])]
        hourly = hourly_panel(rows, "11110515", days)
        _, weekdays, combined = population_summary(hourly, [5, 6], 14, 17)
        assert weekdays["valid_days"].tolist() == [2, 0]
        assert np.isnan(weekdays.at[6, "target"])
        assert combined["status"] == "선택 요일 자료 부족"
        assert np.isnan(combined["target"])
        assert np.isnan(combined["share_pct"])
        assert population_summary(hourly, [6], 14, 17)[2]["status"] == "자료 없음"

    def test_actual_zero_is_valid_and_zero_denominator_has_no_share(self):
        rows, days = sample()
        rows.loc[rows["date"].eq(days[1]), ["target", "total"]] = 0
        _, weekdays, combined = population_summary(
            hourly_panel(rows, "11110515", days), [6], 14, 17
        )
        assert weekdays.at[6, "valid_days"] == 1
        assert combined["target"] == 0
        assert np.isnan(combined["share_pct"])
        assert combined["status"] == "관측"

    def test_population_share_uses_matching_observations_and_weighted_totals(self):
        rows, days = sample()
        rows.loc[rows["date"].eq(days[1]), "total"] = 50
        _, _, combined = population_summary(hourly_panel(rows, "11110515", days), [5, 6], 14, 17)
        self.assertAlmostEqual(combined["share_pct"], 100 * 17.5 / 50)

    def test_multiple_ages_expand_to_cross_columns(self):
        assert target_columns("여성", ["20대", "30대"]) == [
            "여자 20~24세", "여자 25~29세", "여자 30~34세", "여자 35~39세"
        ]
        assert len(target_columns("전체", ["20대", "30대"])) == 8
        assert target_columns("남성", ["70세 이상"]) == ["남자 70세 이상"]

    def test_same_key_sales_ratio_and_rate_denominator(self):
        quarter_data = pd.DataFrame([
            {"quarter": "20221", "dong_code": "11110515", "industry": "CS100010",
             "sales": 1000, "transactions": 0, "total_stores": 182, "ordinary_stores": 160,
             "franchises": 22, "openings": 10, "opening_rate": 6, "closings": 0, "closing_rate": 0},
            {"quarter": "20231", "dong_code": "11110515", "industry": "CS100010",
             "sales": 1800, "transactions": 12, "total_stores": 0, "ordinary_stores": 0,
             "franchises": 0, "openings": 0, "opening_rate": 0, "closings": 0, "closing_rate": 0},
        ])
        values = quarterly_metrics(quarter_data, "CS100010", ["11110515"]).xs("11110515", level="dong_code")
        assert np.isnan(values.at["20221", "per_transaction"])
        assert values.at["20231", "per_transaction"] == 150
        assert values.at["20221", "opening_rate"] == 6
        assert values.at["20221", "closing_rate"] == 0
        assert np.isnan(values.at["20231", "opening_rate"])
        assert values.at["20231", "opening_rate_raw"] == 0
        assert values.at["20231", "sales_yoy"] == 80
        assert np.isnan(values.at["20231", "transactions_yoy"])
        assert np.isnan(values.at["20222", "sales"])

    def test_rate_coverage_distinguishes_mismatch_from_missing(self):
        base = {"quarter": "20221", "industry": "CS100010", "sales": 1000,
                "transactions": 10, "total_stores": 10, "ordinary_stores": 10,
                "franchises": 0, "openings": 2, "closings": 0, "closing_rate": 0}
        quarter_data = pd.DataFrame([
            {**base, "dong_code": "11110515", "opening_rate": 20},
            {**base, "dong_code": "11110680", "opening_rate": 30},
            {**base, "dong_code": "11110690", "opening_rate": np.nan},
        ])
        values = quarterly_metrics(quarter_data, "CS100010", quarter_data["dong_code"])
        mismatch_key = ("20221", "11110680")
        assert values.at[mismatch_key, "opening_rate_raw"] == 30
        assert not values.at[mismatch_key, "opening_rate_match"]
        assert np.isnan(values.at[mismatch_key, "opening_rate"])
        assert pd.isna(values.at[("20221", "11110690"), "opening_rate_match"])
        assert np.isnan(values.at[mismatch_key, "opening_rate_percentile"])

        coverage = quarter_coverage(values)
        counts = coverage.loc[("opening_rate", "20221")]
        assert counts["observed"] == 1
        assert counts["unavailable"] == 1
        assert counts["rate_mismatch"] == 1
        assert coverage.at[("closing_rate", "20221"), "rate_mismatch"] == 0
