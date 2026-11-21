"""행정동 두 흐름 분석과 읽기 전용 입력 추출."""

import argparse
import hashlib
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager

ROOT = Path(__file__).resolve().parents[2]
WORKSPACE = ROOT / "workspace" / "dong-flow-exploration"
SQL_DIR = Path(__file__).resolve().parent
QUARTERS = tuple(f"{year}{quarter}" for year in range(2022, 2027)
                 for quarter in range(1, 5) if (year, quarter) <= (2026, 2))
QUARTER_KEY = ["quarter", "dong_code", "industry"]
POPULATION_KEY = ["date", "hour", "dong_code"]
METRICS = {
    "total_stores": "전체 점포 수 (개)",
    "sales": "추정매출 (원)",
    "transactions": "거래 건수 (건)",
    "per_transaction": "건당 추정매출 (원/건)",
    "opening_rate": "공표 개업률 (%)",
    "closing_rate": "공표 폐업률 (%)",
    "franchises": "프랜차이즈 점포 수 (개)",
}
RATE_COUNTS = {"opening_rate": "openings", "closing_rate": "closings"}
DENOMINATORS = {"per_transaction": "transactions",
                "opening_rate": "total_stores", "closing_rate": "total_stores"}
AGE_BANDS = {
    "0~9세": ("0~9세",), "10대": ("10~14세", "15~19세"),
    "20대": ("20~24세", "25~29세"), "30대": ("30~34세", "35~39세"),
    "40대": ("40~44세", "45~49세"), "50대": ("50~54세", "55~59세"),
    "60대": ("60~64세", "65~69세"), "70세 이상": ("70세 이상",),
}
SEXES = {"전체": ("여자", "남자"), "여성": ("여자",), "남성": ("남자",)}
WEEKDAYS = tuple("월화수목금토일")
# 공휴일과 대체공휴일. 연휴 사이의 일요일은 같은 요일 비교에 남긴다.
HOLIDAYS_2026 = {
    "2026-09-24": "추석 전날", "2026-09-25": "추석", "2026-09-26": "추석 다음날",
    "2026-10-03": "개천절", "2026-10-05": "개천절 대체공휴일", "2026-10-09": "한글날",
}
REMOTE_QUERY = (
    "cd ~/.local/share/trading-area-project/infra/server && "
    "docker compose exec -T db sh -c "
    """'PGPASSWORD="$READER_PASSWORD" psql -X -q --csv -h 127.0.0.1 """
    "-U dashboard -d trading -v ON_ERROR_STOP=1 -f -'"
)


def export_inputs(destination=WORKSPACE):
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination) as staging:
        for table in ("schema", "metadata", "quarters", "population", "names"):
            query = SQL_DIR / f"dong_flow_{table}.sql"
            with query.open("rb") as source, (Path(staging) / f"{table}.csv").open("wb") as target:
                subprocess.run(
                    ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=7",
                     "data@100.120.80.79", REMOTE_QUERY],
                    stdin=source, stdout=target, check=True,
                )
        for staged_csv in Path(staging).iterdir():
            staged_csv.replace(destination / staged_csv.name)


def check_key(frame, columns):
    if frame[columns].isna().any().any() or frame.duplicated(columns).any():
        raise ValueError(f"빈 키 또는 중복 키: {columns}")


def target_columns(sex, ages):
    if sex not in SEXES or not ages or not set(ages) <= AGE_BANDS.keys():
        raise ValueError("성별과 연령층을 확인하세요.")
    return [f"{prefix} {band}" for prefix in SEXES[sex]
            for age in dict.fromkeys(ages) for band in AGE_BANDS[age]]


def load_inputs(workspace=WORKSPACE, *, sex, ages):
    metadata = pd.read_csv(workspace / "metadata.csv").set_index("source")
    schema = pd.read_csv(workspace / "schema.csv")
    names = pd.read_csv(workspace / "names.csv", dtype={"dong_code": str, "base_month": str})
    monthly_names = names.dropna(subset=["base_month"])
    check_key(monthly_names, ["base_month", "dong_code"])
    quarters = pd.read_csv(workspace / "quarters.csv", dtype=dict.fromkeys(QUARTER_KEY, str))
    check_key(quarters, QUARTER_KEY)
    for source, flag in [("sales", "sales_row"), ("stores", "store_row")]:
        observed = quarters.loc[quarters[flag].eq("t")]
        counts = observed.groupby(observed["quarter"].str[:4].eq("2026")).size()
        if (counts.get(False, 0) != metadata.at[source, "row_count"]
                or counts.get(True, 0) != metadata.at[f"{source}_2026", "row_count"]):
            raise ValueError(f"{source} 조회 행 수가 입력 메타데이터와 다릅니다.")
    if len(monthly_names) != metadata.at["dong_codes", "row_count"]:
        raise ValueError("월별 행정동 코드의 조회 행 수가 입력 메타데이터와 다릅니다.")
    boundary_codes = names.loc[names["boundary_date"].notna(), "dong_code"]
    if boundary_codes.nunique() != metadata.at["dong_boundaries", "row_count"]:
        raise ValueError("참고 경계 코드 수가 입력 메타데이터와 다릅니다.")

    cross_columns = target_columns("전체", tuple(AGE_BANDS))
    source_columns = set(schema.loc[schema["table_name"].eq("population_250m"), "column_name"])
    if not set(cross_columns) <= source_columns:
        raise ValueError("성별×연령 교차 열이 부족합니다.")

    population = load_population(workspace, sex, ages)
    end = pd.to_datetime(metadata.at["population_250m", "last_period"], format="%Y%m%d")
    days = pd.date_range(end=end, periods=56)
    if (population["date"].max() != end or not population["date"].isin(days).all()
            or not population["hour"].isin(range(24)).all()):
        raise ValueError("인구 추출 날짜 또는 시간이 공통 8주 범위를 벗어났습니다.")
    return metadata, schema, names, quarters, population, days


def load_population(workspace, sex, ages):
    selected = target_columns(sex, ages)
    fields = ["total", *selected]
    population = pd.read_csv(
        workspace / "population.csv", usecols=POPULATION_KEY + fields,
        dtype={"dong_code": str}, parse_dates=["date"], na_values=["*"],
    )
    check_key(population, POPULATION_KEY)
    population[fields] = population[fields].apply(pd.to_numeric)
    population["target"] = population[selected].sum(axis=1, min_count=len(selected))
    if sex == "전체" and set(ages) == AGE_BANDS.keys():
        population["target"] = population["total"]
    return population[POPULATION_KEY + ["target", "total"]]


def input_versions(workspace=WORKSPACE):
    rows = []
    for filename in ("metadata.csv", "names.csv", "population.csv", "quarters.csv", "schema.csv"):
        path = workspace / filename
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        rows.append({"file": path.name, "bytes": path.stat().st_size, "sha256": digest})
    return pd.DataFrame(rows)


def representative_dongs(quarters):
    """선택 업종이 바뀌어도 비교선은 2025년 커피(CS100010) 네 분기 거래 합계로 고정한다."""
    sample = quarters.loc[
        quarters["industry"].eq("CS100010") & quarters["quarter"].str.startswith("2025")
    ]
    totals = sample.groupby("dong_code")["transactions"].sum(min_count=4).dropna()
    ordered = totals.rename("transactions").reset_index().sort_values(["transactions", "dong_code"])
    if len(ordered) < 3:
        raise ValueError("대표 동 선정에 필요한 2025년 커피 관측이 부족합니다.")
    ranks = [len(ordered) - 1, (len(ordered) - 1) // 2, 0]
    result = ordered.iloc[ranks].copy()
    result["rank_ascending"] = [rank + 1 for rank in ranks]
    result["observed_dongs"] = len(ordered)
    return result.set_axis(["상", "중", "하"])


def quarterly_metrics(quarters, industry, dong_codes):
    sample = quarters.loc[quarters["industry"].eq(industry)].set_index(["quarter", "dong_code"])
    if sample.empty:
        raise ValueError(f"분기 원천에서 업종을 찾을 수 없습니다: {industry}")
    panel = pd.MultiIndex.from_product([QUARTERS, dong_codes], names=sample.index.names)
    values = sample.reindex(panel).copy()
    values["per_transaction"] = values["sales"].div(values["transactions"].where(values["transactions"] > 0))
    values["store_components_match"] = values["total_stores"].eq(values["ordinary_stores"] + values["franchises"])
    for rate, count in RATE_COUNTS.items():
        stores = values["total_stores"].where(values["total_stores"] > 0)
        events = values[count] * 100
        # 정수 연산으로 0.1%와 1%에서의 반올림을 차례로 재현한다.
        tenths = (20 * events + stores) // (2 * stores)
        values[f"{rate}_match"] = values[rate].eq((tenths + 5) // 10).where(
            stores.notna() & events.notna() & values[rate].notna()
        )
        values[f"{rate}_raw"] = values[rate]
        values[rate] = values[rate].where(values[f"{rate}_match"].eq(True))

    for metric in METRICS:
        series = values[metric]
        groups = series.groupby(level="quarter")
        values[f"{metric}_percentile"] = (groups.rank() - 0.5).div(groups.transform("count")) * 100
        prior = series.groupby(level="dong_code").shift(4)
        delta = series - prior
        values[f"{metric}_yoy"] = delta if metric in RATE_COUNTS else 100 * delta.div(prior.where(prior > 0))
    return values


def quarter_coverage(values):
    rows = {}
    for metric in METRICS:
        observed = values[metric]
        counts = pd.DataFrame({
            "observed": observed.notna(), "unavailable": observed.isna(), "zeros": observed.eq(0),
        })
        if metric in RATE_COUNTS:
            # False는 검산 불일치다. 검산에 필요한 입력이 없으면 미판정이다.
            mismatch = values[f"{metric}_match"].eq(False).fillna(False)
            counts["unavailable"] &= ~mismatch
            counts["rate_mismatch"] = mismatch
        counts = counts.groupby(level="quarter").sum()
        denominator = DENOMINATORS.get(metric)
        if denominator:
            base = values[denominator]
            counts["zero_denominator"] = base.eq(0).groupby(level="quarter").sum()
            small = base.between(1, 9) & observed.notna()
            counts["small_denominator"] = small.groupby(level="quarter").sum()
        rows[metric] = counts
    return pd.concat(rows, names=["metric", "quarter"])


def hourly_panel(population, dong_code, days):
    source = population.loc[population["dong_code"].eq(dong_code)].set_index(["date", "hour"])
    grid = pd.MultiIndex.from_product([days, range(24)], names=["date", "hour"])
    values = source[["target", "total"]].reindex(grid)
    values["weekday"] = values.index.get_level_values("date").dayofweek
    return values


def population_summary(hourly, weekdays, start, end, excluded_dates=()):
    weekdays = list(dict.fromkeys(weekdays))
    if (not weekdays or not set(weekdays) <= set(range(7))
            or start not in range(24) or end not in range(1, 25) or start >= end):
        raise ValueError("요일과 같은 날 안의 시작·종료 시각을 확인하세요.")
    dates = hourly.index.get_level_values("date")
    hours = hourly.index.get_level_values("hour")
    mask = hourly["weekday"].isin(weekdays) & (hours >= start) & (hours < end)
    selected = hourly.loc[mask & ~dates.isin(pd.to_datetime(list(excluded_dates)))]
    matched = selected[["target", "total"]].dropna()
    complete = matched.groupby(level="date").size().eq(end - start)
    by_day = matched.groupby(level="date").mean().loc[complete]
    by_day = by_day.reindex(selected.index.get_level_values("date").unique())
    groups = by_day.groupby(by_day.index.dayofweek)
    by_weekday = groups.mean().reindex(weekdays)
    by_weekday["valid_days"] = groups["target"].count().reindex(weekdays, fill_value=0)
    by_weekday["expected_days"] = groups.size().reindex(weekdays, fill_value=0)
    by_weekday["share_pct"] = 100 * by_weekday["target"].div(by_weekday["total"].where(by_weekday["total"] > 0))

    mean = by_weekday[["target", "total"]].mean(skipna=False)
    share = 100 * mean["target"] / mean["total"] if mean["total"] > 0 else np.nan
    valid_days = int(by_weekday["valid_days"].sum())
    status = "자료 없음" if valid_days == 0 else "선택 요일 자료 부족" if by_weekday["valid_days"].eq(0).any() else "관측"
    combined = {
        "target": mean["target"], "total": mean["total"], "share_pct": share,
        "valid_days": valid_days, "expected_days": int(by_weekday["expected_days"].sum()),
        "last_valid_date": by_day["target"].last_valid_index(), "status": status,
    }
    return by_day, by_weekday, combined


def hourly_patterns(hourly):
    """같은 요일·시간의 8회 관측을 비교한다."""
    matched = hourly[["target", "total"]].where(hourly[["target", "total"]].notna().all(axis=1))
    groups = matched.groupby([hourly["weekday"], matched.index.get_level_values("hour")])
    patterns = groups.mean()
    patterns["share_pct"] = 100 * patterns["target"].div(patterns["total"].where(patterns["total"] > 0))
    patterns["valid_days"] = groups["target"].count()
    patterns["range"] = groups["target"].max() - groups["target"].min()
    patterns["variance"] = groups["target"].var()
    return patterns


def latest_names(names, month):
    lookup = names.loc[names["base_month"].fillna("").between("1", month)]
    lookup = lookup.sort_values("base_month").drop_duplicates("dong_code", keep="last")
    return lookup.set_index("dong_code")["dong_name"].to_dict()


def quarter_figures(quarters, coverage, representatives, names, output):
    fig, axes = plt.subplots(4, 2, figsize=(13, 12), layout="constrained")
    latest = np.arange(len(QUARTERS))
    for ax, (metric, label) in zip(axes.flat, METRICS.items()):
        distribution = quarters[metric].groupby(level="quarter").quantile([0.1, 0.5, 0.9]).unstack()
        ax.fill_between(latest, distribution[0.1], distribution[0.9], alpha=0.18, label="서울 10~90백분위")
        ax.plot(latest, distribution[0.5], color="dimgray", linestyle=":", label="서울 중앙값")
        for code in representatives:
            ax.plot(latest, quarters[metric].xs(code, level="dong_code"),
                    marker=".", linewidth=1.25, label=names.get(code, code))
        ax.set_title(label, loc="left")
        ax.set_xticks(latest[::2], [f"{key[:4]} Q{key[-1]}" for key in QUARTERS[::2]], rotation=30)
        ax.ticklabel_format(axis="y", style="plain", useOffset=False)
        ax.grid(axis="y", alpha=0.2)
    handles, labels = axes[0, 0].get_legend_handles_labels()
    axes.flat[-1].axis("off")
    axes.flat[-1].legend(handles, labels, loc="center", frameon=False)
    fig.suptitle("업종 후보별 18개 분기와 서울 동 분포")
    save_figure(fig, output / "quarter-series.png")

    fig, axes = plt.subplots(2, 2, figsize=(13, 7), layout="constrained")
    for ax, (column, title) in zip(axes.flat, [
        ("unavailable", "후보값 자료 없음"), ("zeros", "관측값 0"),
        ("small_denominator", "양의 작은 분모 (1~9)"), ("zero_denominator", "분모 0"),
    ]):
        table = coverage[column].unstack("metric")
        for metric in METRICS:
            if table[metric].notna().any():
                ax.plot(latest, table[metric], marker=".", label=METRICS[metric])
        ax.set_title(f"{title} 동 수", loc="left")
        ax.set_xticks(latest[::2], [f"{key[:4]} Q{key[-1]}" for key in QUARTERS[::2]], rotation=30)
        ax.grid(axis="y", alpha=0.2)
        ax.legend(fontsize=7, frameon=False)
    save_figure(fig, output / "quarter-coverage.png")


def population_figures(patterns, daily, comparisons, label, output):
    credit = "출처: 서울특별시·KT, 서울시 통신데이터"
    fig, axes = plt.subplots(2, 2, figsize=(13, 7), layout="constrained")
    for ax, (column, title) in zip(axes.flat, [
        ("target", "타겟 평균 (명)"), ("total", "전체 평균 (명)"),
        ("share_pct", "타겟 비율 (%)"), ("valid_days", "유효 관측일 (일)"),
    ]):
        matrix = patterns[column].unstack("hour")
        image = ax.imshow(matrix, aspect="auto", cmap="viridis",
                          **({"vmin": 0, "vmax": 8} if column == "valid_days" else {}))
        ax.set_yticks(range(7), WEEKDAYS)
        ax.set_xticks(range(0, 24, 2))
        ax.set_xlabel("관측 시 (한국 시간)")
        ax.set_title(title, loc="left")
        fig.colorbar(image, ax=ax)
    fig.suptitle(f"{label} · 요일과 시간별 8주 생활인구\n{credit}")
    save_figure(fig, output / "population-heatmap.png")

    fig, axes = plt.subplots(2, 1, figsize=(12, 7), layout="constrained")
    for weekday, group in daily.groupby(daily.index.dayofweek):
        axes[0].plot(group.index, group["target"], marker="o", label=WEEKDAYS[weekday])
        special = group.loc[group.index.isin(pd.to_datetime(list(HOLIDAYS_2026)))]
        axes[0].scatter(special.index, special["target"], marker="x", color="black", zorder=4)
    axes[0].set(ylabel="영업시간 타겟 평균 (명)", title="선택 요일별 주간 관측 (× 공휴일)")
    if not daily.empty:
        axes[0].legend(title="요일", frameon=False)
    for weekday, group in patterns.groupby(level="weekday"):
        axes[1].plot(group.index.get_level_values("hour"), group["range"], label=WEEKDAYS[weekday])
    axes[1].set(xlabel="관측 시 (한국 시간)", ylabel="최대-최소 (명)", title="같은 요일·시간의 8주 관측 범위")
    axes[1].legend(ncols=7, frameon=False)
    fig.suptitle(f"{label} · 주간별 변동\n{credit}")
    save_figure(fig, output / "population-weekly.png")

    fig, axes = plt.subplots(2, 2, figsize=(12, 7), layout="constrained")
    for ax, (column, title) in zip(axes.flat, [
        ("target", "타겟 평균 (명)"), ("total", "전체 평균 (명)"),
        ("share_pct", "타겟 비율 (%)"), ("valid_days", "유효 관측일 (일)"),
    ]):
        table = comparisons[column].unstack("condition")
        table = table.rename(index=dict(enumerate(WEEKDAYS)))
        positions = np.arange(len(table))
        number_format = {"target": ",.1f", "total": ",.1f", "share_pct": ".3f", "valid_days": ".0f"}[column]
        for offset, condition in enumerate(table.columns):
            data = table[condition]
            x = positions + (offset - 0.5) * 0.34
            bars = ax.bar(x, data, width=0.34, label=condition)
            ax.bar_label(bars, labels=[format(value, number_format) if pd.notna(value) else "" for value in data],
                         padding=2, fontsize=8)
            for position in x[data.isna()]:
                ax.annotate("자료 없음", (position, 0), ha="center", va="bottom", fontsize=7)
        ax.set_xticks(positions, table.index)
        ax.set_title(title, loc="left")
        ax.margins(y=0.15)
    handles, condition_labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, condition_labels, loc="outside upper center", ncols=2, frameon=False)
    fig.suptitle(f"{label} · 공휴일 포함·제외\n{credit}")
    save_figure(fig, output / "population-holidays.png")


def save_figure(figure, path):
    figure.savefig(path, dpi=150)
    plt.close(figure)


def configure_figures():
    fonts = {font.name for font in font_manager.fontManager.ttflist}
    preferred = ("Malgun Gothic", "AppleGothic", "Noto Sans CJK KR", "NanumGothic")
    family = next((font for font in preferred if font in fonts), None)
    if family is None:
        raise RuntimeError("한글 글꼴을 설치한 뒤 새 커널에서 실행하세요.")
    plt.rcParams.update({"font.family": family, "axes.unicode_minus": False})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="행정동 분석 입력 조회")
    parser.add_argument("command", choices=["export"])
    parser.parse_args()
    export_inputs()
