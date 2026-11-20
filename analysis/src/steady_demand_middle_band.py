"""Explore which indicators distinguish demand within similar recent trade ranges."""

import matplotlib.pyplot as plt
import pandas as pd

from analysis.src.demand_validation_readiness import LABELS


INDICATORS = ("sales_won", "stores", "opening_pct", "closure_pct")


def middle_band(features, trim_fraction):
    if not 0 <= trim_fraction < 0.5:
        raise ValueError("양쪽에서 제외할 비율은 0 이상 0.5 미만이어야 합니다.")
    ordered = features.loc[features.eligible].rename_axis("area").sort_values(
        ["recent_trade", "area"], ascending=[True, True]
    )
    drop = int(len(ordered) * trim_fraction)
    return ordered.iloc[drop:len(ordered) - drop]


def split_indicators(pool, band_count=4):
    if not 2 <= band_count <= len(pool) // 2:
        raise ValueError("거래 구간 수는 2개 이상의 동을 각 구간에 포함할 수 있어야 합니다.")
    # Split by ordered rows to keep the number of districts close across bands.
    position = pd.Series(range(len(pool)), index=pool.index)
    bands = pd.qcut(position, q=band_count, labels=False).add(1).rename("trade_band")
    medians = pool[list(INDICATORS)].groupby(bands).transform("median")
    above = pool[list(INDICATORS)].gt(medians)
    return bands, above


def compare_indicator_groups(pool, bands, above, outcomes):
    frame = pool.assign(trade_band=bands, steady_demand=outcomes.steady_demand)
    membership = above.rename_axis(columns="indicator").stack().rename("above").reset_index()
    membership = membership.join(frame[["trade_band", "steady_demand"]], on="area")
    counts = membership.groupby(["indicator", "trade_band", "above"]).steady_demand.agg(
        districts="size", judged="count", hits="sum"
    ).unstack("above")
    counts = counts.reindex(columns=pd.MultiIndex.from_product(
        [["districts", "judged", "hits"], [False, True]], names=counts.columns.names
    )).fillna(0).astype(int)
    counts.columns = [f"{measure}_{'high' if high else 'low'}" for measure, high in counts.columns]
    counts["rate_low"] = counts.hits_low.div(counts.judged_low.where(counts.judged_low.gt(0))).mul(100)
    counts["rate_high"] = counts.hits_high.div(counts.judged_high.where(counts.judged_high.gt(0))).mul(100)
    counts["difference_pp"] = counts.rate_high - counts.rate_low
    return counts


def plot_group_differences(comparison):
    values = comparison.difference_pp.unstack("trade_band").reindex(INDICATORS)
    values.columns = [f"구간 {band}" for band in values]
    values["구간 평균"] = values.mean(axis=1)
    limit = max(1, values.abs().max().max())
    fig, ax = plt.subplots(figsize=(8.4, 3.6), layout="constrained")
    heatmap = ax.imshow(values.to_numpy(), cmap="RdBu", vmin=-limit, vmax=limit, aspect="auto")
    ax.set(title="최근 거래 규모별 지표 상·하 그룹의 충족률 차이",
           xticks=range(len(values.columns)), xticklabels=values.columns,
           yticks=range(len(values.index)), yticklabels=[LABELS[item] for item in values.index])
    for row, differences in enumerate(values.to_numpy()):
        for column, difference in enumerate(differences):
            label = f"{difference:+.1f}" if pd.notna(difference) else "·"
            ax.text(column, row, label, ha="center", va="center",
                    color="white" if abs(difference) > limit * 0.65 else "#182323")
    fig.colorbar(heatmap, ax=ax, label="중앙값 초과 - 이하 (%p)")
    return fig
