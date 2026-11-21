"""팀 DB 읽기 계정으로 적재 범위와 노트북 계산을 대조한다."""

import hashlib
from io import BytesIO
import json
import subprocess

import numpy as np
import pandas as pd

from analysis.src.dong_flow import (
    METRICS, QUARTERS, QUARTER_KEY, REMOTE_QUERY, SQL_DIR, check_key, quarterly_metrics,
)

COFFEE = "CS100010"
DERIVED = [f"{metric}_{suffix}" for suffix in ("yoy", "percentile") for metric in METRICS]
COLUMNS = [*METRICS, *DERIVED]
SOURCES = {"sales_row": "sales_source", "store_row": "stores_source"}
GROUP = ["quarter", "industry"]
DF_A2 = {
    "sales": (4403365282, -4.35, 89.19),
    "transactions": (350831, -1.62, 81.35),
    "total_stores": (124, 7.83, 88.35),
    "opening_rate": (8, 6, 90.24),
    "closing_rate": (6, 4, 77.88),
    "per_transaction": (12551, -2.77, 97.51),
    "franchises": (2, 100, 4.59),
}


def read_sql(sql):
    query = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=7", "-o", "StrictHostKeyChecking=yes",
         "data@100.120.80.79", REMOTE_QUERY],
        input=sql.encode(), stdout=subprocess.PIPE, check=True,
    )
    return pd.read_csv(BytesIO(query.stdout), dtype=dict.fromkeys(QUARTER_KEY, str))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest_codes(codes):
    return hashlib.md5(",".join(sorted(codes)).encode(), usedforsecurity=False).hexdigest()


def verify():
    raw = read_sql((SQL_DIR / "dong_flow_quarters.sql").read_text(encoding="utf-8"))
    raw = raw.loc[raw["quarter"].isin(QUARTERS)]
    check_key(raw, QUARTER_KEY)
    monthly_dongs = read_sql("SELECT dong_code FROM dong_raw.dong_codes WHERE base_month = '202610';")
    dongs = sorted(set(raw["dong_code"]) | set(monthly_dongs["dong_code"]))
    check_columns = ", ".join(f"count(*) - count({column}) AS {column}" for column in COLUMNS)
    source_checks = ", ".join(
        f"md5(string_agg(dong_code, ',' ORDER BY dong_code) FILTER (WHERE {source} IS NOT NULL)) AS {flag}"
        for flag, source in SOURCES.items()
    )
    summary = read_sql(f"""
        SELECT quarter, industry, count(*) AS rows, count(*) - count(DISTINCT dong_code) AS duplicate_keys,
               md5(string_agg(dong_code, ',' ORDER BY dong_code)) AS dong_keys,
               count(sales_source) AS sales_rows, count(stores_source) AS store_rows, {source_checks},
               {check_columns}
        FROM dong_stats.industry_quarter
        GROUP BY quarter, industry;
    """).set_index(GROUP).sort_index()

    expected_groups = pd.MultiIndex.from_product([QUARTERS, sorted(raw["industry"].unique())], names=GROUP)
    require(summary.index.equals(expected_groups), "저장된 업종·분기 목록이 원천 범위와 다릅니다.")
    require(summary["rows"].eq(len(dongs)).all() and summary["dong_keys"].eq(digest_codes(dongs)).all(),
            "저장된 행정동 키가 원천과 코드표의 합집합과 다릅니다.")
    require(summary["duplicate_keys"].eq(0).all(), "행정동·분기·업종 키 중복이 있습니다.")
    for flag in SOURCES:
        observed = raw.loc[raw[flag].eq("t")].groupby(GROUP)["dong_code"]
        counts = observed.size().reindex(expected_groups, fill_value=0)
        hashes = observed.agg(digest_codes).reindex(expected_groups)
        require(summary[f"{flag}s"].equals(counts), f"{flag} 원천 행 수 불일치")
        require(summary[flag].fillna("").equals(hashes.fillna("")), f"{flag} 원천 키 불일치")

    expected = {industry: quarterly_metrics(raw, industry, dongs) for industry in expected_groups.levels[1]}
    null_counts = pd.concat({industry: panel[COLUMNS].isna().groupby(level="quarter").sum()
                             for industry, panel in expected.items()}, names=["industry"])
    null_counts = null_counts.reorder_levels(GROUP).sort_index()
    require(summary[COLUMNS].equals(null_counts), "업종·분기별 값/전년 대비/백분위 결측 수 불일치")

    coffee = read_sql("""
        SELECT * FROM dong_stats.industry_quarter WHERE industry = 'CS100010';
    """).set_index(["quarter", "dong_code"]).sort_index()
    reference = expected[COFFEE].sort_index()
    require(coffee.index.equals(reference.index), "커피 행의 키 불일치")
    exact = [metric for metric in METRICS if metric != "per_transaction"] + ["openings", "closings"]
    decimal = ["per_transaction", *DERIVED]
    same_exact = coffee[exact].eq(reference[exact]) | (coffee[exact].isna() & reference[exact].isna())
    same_decimal = pd.DataFrame(
        np.isclose(coffee[decimal], reference[decimal], rtol=1e-12, atol=1e-9, equal_nan=True),
        index=coffee.index, columns=decimal,
    )
    matches = pd.concat([same_exact, same_decimal], axis=1)
    mismatch_count = int((~matches.all(axis=1)).sum())
    require(mismatch_count == 0, f"커피 {mismatch_count}행 불일치, 값별 불일치 {(~matches).sum().to_dict()}")

    sample = coffee.loc[("20262", "11110515")]
    for metric, target in DF_A2.items():
        actual = (round(sample[metric]), round(sample[f"{metric}_yoy"], 2),
                  round(sample[f"{metric}_percentile"], 2))
        require(actual == target, f"DF-A2 {metric} 표시값 불일치: {actual} / {target}")
    require(sample["openings"] == 10 and sample["closings"] == 7, "DF-A2 개업·폐업 건수 불일치")
    sinsoldong = coffee.loc[("20262", "11230515")]
    require(sinsoldong[list(METRICS)].isna().all(), "신설동 결측 예시 불일치")
    reasons = json.loads(sinsoldong["value_missing_reasons"])
    require(reasons["sales"] == "missing_sales_row" and reasons["total_stores"] == "missing_stores_row",
            "신설동 결측 사유 불일치")
    latest = coffee.loc["20262"]
    small_cases = latest.loc[
        latest["total_stores"].between(1, 9) & latest[["opening_rate", "closing_rate"]].notna().all(axis=1)
    ]
    require(not small_cases.empty, "유효한 공표율과 점포 수 1~9개를 함께 갖는 사례가 없습니다.")
    require(small_cases["small_denominator"].eq("t").all(), "작은 분모 플래그 불일치")
    small = small_cases.iloc[0]
    display = read_sql("SELECT metric_key, visible FROM dong_stats.industry_display_items ORDER BY display_order;")
    require(set(display["metric_key"]) == set(METRICS), "표시 설정의 지표 목록 불일치")
    print("현재 표시 지표", display.loc[display["visible"].eq("t"), "metric_key"].tolist())

    print(f"동 {len(dongs)} / 분기 {len(QUARTERS)} / 업종 {len(expected)} / 적재 행 {summary['rows'].sum()} / "
          f"중복 {summary['duplicate_keys'].sum()} / 원천 합집합 {len(raw)} / "
          f"매출 원천 {summary['sales_rows'].sum()} / 점포 원천 {summary['store_rows'].sum()}")
    print(f"커피 {len(coffee)}행, 값·백분위·전년 대비·개폐업 건수 불일치 {mismatch_count}행")
    print("값별 결측 수", summary[list(METRICS)].sum().to_dict())
    print("전년 대비 결측 수", summary[[f"{m}_yoy" for m in METRICS]].sum().to_dict())
    print("대표 조건", DF_A2, "개업", int(sample["openings"]), "폐업", int(sample["closings"]),
          "적재 시각", sample["loaded_at"])
    print("신설동 결측 사유", reasons)
    print("작은 분모", small.name, small[
        ["total_stores", "openings", "opening_rate", "closings", "closing_rate", "small_denominator"]].to_dict())


if __name__ == "__main__":
    verify()
