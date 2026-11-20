"""Run the preplanned Seoul administrative-dong demand comparison."""

import matplotlib.pyplot as plt
import pandas as pd

from analysis.src.coffee_boundary_audit import checked_file
from analysis.src.demand_validation_readiness import (
    SELECTION_QUARTERS,
    audit_inputs,
    input_manifest,
    read_statistics,
)


EVALUATION_QUARTERS = ("20251", "20252", "20253", "20254")
REQUIRED_QUARTERS = 3
BASELINE = "transactions"
RULES = {
    "sales_won": ("sales_won", True, "추정매출 높음"),
    "stores": ("stores", True, "점포 수 많음"),
    "opening_pct": ("opening_pct", True, "개업률 높음"),
    "closure_pct": ("closure_pct", False, "폐업률 낮음"),
    "stores_reversed": ("stores", False, "점포 수 적음"),
    "opening_reversed": ("opening_pct", False, "개업률 낮음"),
}
RULE_LABELS = {BASELINE: "거래 건수만", **{rule: label for rule, (_, _, label) in RULES.items()}}


def load_selection(root, industry):
    panel, _, _, valid, outside = audit_inputs(root, SELECTION_QUARTERS, industry)
    if len(outside):
        raise ValueError("선정 원본에 참고 목록 밖 행정동 코드가 있습니다.")
    latest = panel.xs(SELECTION_QUARTERS[-1])
    features = latest[["name", "reference_polygon", "sales_won", "stores", "openings", "closures",
                       "opening_pct", "closure_pct"]].copy()
    usable_trade = panel.transactions.where(valid.transactions)
    features["recent_trade"] = usable_trade.groupby(level="area").sum(min_count=len(SELECTION_QUARTERS))
    features["eligible"] = (
        features.recent_trade.notna() & valid.xs(SELECTION_QUARTERS[-1]).all_core & features.reference_polygon
    )
    return features


def rank_candidates(features, keep, *, minimum_stores=0, reverse=False):
    pool = features.loc[features.eligible & features.stores.ge(minimum_stores)]
    if not 0 < keep <= len(pool):
        raise ValueError("남길 후보 수는 공통 후보군 범위 안이어야 합니다.")
    # Twice the midrank preserves exact ties. Dividing by the common pool size
    # would express the same ordering as an equal-weight sum of percentiles.
    trade_rank = pool.recent_trade.rank().mul(2).astype("int64")
    scores = {BASELINE: trade_rank}
    for rule, (field, ascending, _) in RULES.items():
        if reverse or not rule.endswith("_reversed"):
            scores[rule] = trade_rank + pool[field].rank(ascending=ascending).mul(2).astype("int64")
    score_table = pd.DataFrame(scores).rename_axis("area")
    ranks = pd.DataFrame(index=score_table.index)
    for rule in scores:
        chosen = score_table.sort_values([rule, "area"], ascending=[False, True]).index[:keep]
        ranks[rule] = pd.Series(range(1, keep + 1), index=chosen, dtype="Int64")
    return ranks


def read_evaluation(root, reference, industry):
    spec = input_manifest(root)
    path = checked_file(root / "data/raw", spec["outcomes"])
    raw = read_statistics(path, spec["encoding"], EVALUATION_QUARTERS, industry,
                          {"행정동_코드_명": "sales_name", "당월_매출_건수": "transactions"})
    grid = pd.MultiIndex.from_product([EVALUATION_QUARTERS, reference.index], names=["quarter", "area"])
    outside = raw.index.difference(grid)
    panel = pd.DataFrame(index=grid).join(reference, on="area").join(raw)
    matching = panel.sales_name.eq(panel.name) & panel.reference_polygon
    transactions = panel.transactions.where(matching)
    stats = transactions.groupby(level="quarter").agg(["count", "median"])
    stats["reference_areas"] = len(reference)
    stats["missing_rows"] = panel.sales_name.isna().groupby(level="quarter").sum()
    stats["missing_values"] = (matching & panel.transactions.isna()).groupby(level="quarter").sum()
    stats["name_mismatch"] = (panel.sales_name.notna() & panel.sales_name.ne(panel.name)).groupby(level="quarter").sum()
    stats["outside_reference"] = outside.get_level_values("quarter").value_counts().reindex(stats.index, fill_value=0)
    if stats["median"].isna().any():
        raise ValueError("평가 분기별 서울 거래 건수 중앙값을 계산할 수 없습니다.")
    trade = transactions.unstack("quarter")
    meets = trade.ge(stats["median"], axis="columns")
    return trade, stats, classify_demand(meets)


def classify_demand(meets):
    if list(meets.columns) != list(EVALUATION_QUARTERS):
        raise ValueError("판정에는 평가 기간 네 분기가 필요합니다.")
    passing = meets.sum(axis=1)
    missing = meets.isna().sum(axis=1)
    result = pd.Series(pd.NA, index=meets.index, dtype="boolean", name="steady_demand")
    result.loc[passing.ge(REQUIRED_QUARTERS)] = True
    result.loc[passing.add(missing).lt(REQUIRED_QUARTERS)] = False
    return pd.DataFrame({"quarters_met": passing, "quarters_missing": missing, "steady_demand": result})


def compare_rules(ranks, outcomes):
    result = outcomes.steady_demand.reindex(ranks.index)
    qualified = result.fillna(False)
    unresolved = result.isna()
    baseline = ranks[BASELINE].notna()
    rows = []
    for rule in ranks:
        selected = ranks[rule].notna()
        added = selected & ~baseline
        removed = baseline & ~selected
        passed = int((selected & qualified).sum())
        uncertain = int((selected & unresolved).sum())
        size = int(selected.sum())
        rows.append({
            "rule": rule, "selected": size, "passed": passed, "unresolved": uncertain,
            "passed_pct": 100 * passed / size, "possible_passed_pct": 100 * (passed + uncertain) / size,
            "missed": int((~selected & qualified).sum()),
            "newly_found": int((added & qualified).sum()), "newly_missed": int((removed & qualified).sum()),
        })
    summary = pd.DataFrame(rows).set_index("rule")
    summary["change_in_passed"] = summary.passed - summary.loc[BASELINE, "passed"]
    return summary


def plot_main(summary):
    plotted = summary.rename(index=RULE_LABELS)
    bars = pd.DataFrame({"기준 충족": plotted.passed,
                         "기준 미달": plotted.selected - plotted.passed - plotted.unresolved,
                         "판정 보류": plotted.unresolved})
    ax = bars.plot.barh(stacked=True, color=["#246b72", "#cad7d7", "#e9a568"], figsize=(8, 4))
    for series in ax.containers:
        ax.bar_label(series, labels=[str(int(value)) if value else "" for value in series.datavalues],
                     label_type="center", color="#182323", bbox={"facecolor": "white", "edgecolor": "none", "pad": 2})
    ax.set(title="선별 방식별 꾸준한 거래 기준 충족", xlabel="선택한 행정동 수", ylabel="")
    ax.invert_yaxis()
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncols=3, frameon=False)
    ax.figure.tight_layout()
    return ax.figure


def plot_sensitivity(scenarios):
    changes = {
        label: table.change_in_passed.drop(BASELINE).mul(100).div(table.selected.iloc[0])
        for label, table in scenarios.items()
    }
    tested_rules = [rule for rule in RULES if any(rule in values.index for values in changes.values())]
    points = pd.DataFrame(changes).reindex(tested_rules).rename(index=RULE_LABELS)
    limit = max(1, points.abs().max().max())
    fig, ax = plt.subplots(figsize=(9, 4.6), layout="constrained")
    heatmap = ax.imshow(points.to_numpy(), cmap="RdBu", vmin=-limit, vmax=limit, aspect="auto")
    ax.set(title="조건 변경에 따른 기준선 대비 충족 비율 차이",
           xticks=range(len(points.columns)), xticklabels=points.columns,
           yticks=range(len(points.index)), yticklabels=points.index)
    for y, row in enumerate(points.itertuples(index=False, name=None)):
        for x, value in enumerate(row):
            label = "·"
            if pd.notna(value):
                label = f"{value:+g}" if value else "0"
            color = "white" if abs(value) > limit * 0.65 else "#182323"
            ax.text(x, y, label, ha="center", va="center", color=color)
    fig.colorbar(heatmap, ax=ax, label="%p")
    return fig


def plot_switches(summary):
    compared = summary.drop(BASELINE).rename(index=RULE_LABELS)
    switches = pd.DataFrame({
        "새로 고른 기준 충족 동": compared.newly_found,
        "놓친 기준 충족 동": -compared.newly_missed,
    })
    ax = switches.plot.barh(color=["#246b72", "#ad5e39"], figsize=(8, 3.8))
    for bars in ax.containers:
        ax.bar_label(bars, labels=[str(abs(int(n))) for n in bars.datavalues], padding=4)
    ax.axvline(0, color="#536467", linewidth=0.8)
    ax.set(title="지표를 더했을 때 기준선과 달라진 후보", xlabel="기준 충족 행정동 수", ylabel="")
    ax.xaxis.set_major_formatter(lambda value, _: f"{abs(value):g}")
    ax.margins(x=0.1)
    ax.invert_yaxis()
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.18), ncols=2, frameon=False)
    ax.figure.tight_layout()
    return ax.figure
