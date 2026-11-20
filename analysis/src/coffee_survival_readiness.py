"""Audit input coverage and time windows for the coffee shop follow-up."""

import json
from zipfile import ZipFile

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

from analysis.src.coffee_boundary_audit import checked_file, read_list
from analysis.src.coffee_history import read_history


def manifest(root, name):
    return json.loads((root / "evals" / f"{name}.json").read_text(encoding="utf-8"))


def load_quarters(root):
    extra = manifest(root, "coffee-survival-v1")["archives"]
    archives = extra + manifest(root, "coffee-history-v1")["archives"]
    panel, file_counts = read_history(root, extra_archives=extra)
    raw = root / "data/raw"
    boundary = manifest(root, "coffee-boundary-v1")
    v3, v4 = (read_list(raw, boundary["lists"][version]) for version in ("v3", "v4"))
    shared = v3.join(v4, how="inner", lsuffix="_v3", rsuffix="_v4")
    stable = shared.loc[shared.name_v3.eq(shared.name_v4) & shared.area_m2_v3.eq(shared.area_m2_v4)]
    panel["same_list_metadata"] = panel.sales_name.eq(panel.area.map(stable.name_v3))

    versions = []
    for entry in archives:
        with ZipFile(raw / "seoul-quarter-files" / entry["file"]) as archive:
            content, = archive.infolist()
        versions.append({
            "year": entry["year"], "source": entry["source"],
            "catalog_updated": entry["updated"],
            "zip_member_date": pd.Timestamp(*content.date_time[:3]).date().isoformat(),
            "downloaded_at": entry["downloaded_at"],
        })
    return panel, file_counts, pd.DataFrame(versions)


def coverage(panel):
    sales_absent = panel.sales_name.isna()
    stores_absent = panel.store_name.isna()
    both_present = ~sales_absent & ~stores_absent
    counts = panel.assign(
        joint_same_metadata=panel.joint & panel.same_list_metadata,
        sales_absent=sales_absent,
        stores_absent=stores_absent,
        name_difference=both_present & ~panel.name_match,
        missing_measure=panel.name_match & ~panel.joint,
    ).groupby("quarter").agg(
        observed_keys=("area", "size"),
        joint=("joint", "sum"),
        joint_same_metadata=("joint_same_metadata", "sum"),
        sales_absent=("sales_absent", "sum"),
        stores_absent=("stores_absent", "sum"),
        name_difference=("name_difference", "sum"),
        missing_measure=("missing_measure", "sum"),
    )
    counts["missing_joint"] = counts.observed_keys - counts.joint
    counts["joint_other_metadata"] = counts.joint - counts.joint_same_metadata
    return counts


def complete_areas(panel):
    measures = {"joint_quarters": ("joint", "sum"), "names": ("sales_name", "nunique")}
    if "same_list_metadata" in panel:
        measures["list_quarters"] = ("same_list_metadata", "sum")
    areas = panel.groupby("area").agg(**measures)
    return areas.loc[areas.joint_quarters.eq(panel.quarter.nunique()) & areas.names.eq(1)]


def coverage_by_area_type(root, first_quarter):
    extra = manifest(root, "coffee-survival-v1")["archives"]
    panel, _ = read_history(root, extra_archives=extra, all_area_types=True)
    window = panel.loc[panel.quarter.ge(first_quarter)]
    if first_quarter not in set(window.quarter):
        raise ValueError(f"입력 분기 범위 밖 · {first_quarter}")
    quarter_count = window.quarter.nunique()
    rows = []
    for area_type, group in window.groupby("area_type"):
        complete = len(complete_areas(group)) if group.quarter.nunique() == quarter_count else 0
        rows.append((area_type, group.area.nunique(), complete))
    return pd.DataFrame(rows, columns=["area_type", "observed", "complete"]).set_index("area_type")


def plot_area_types(counts):
    names = {"A": "골목상권", "D": "발달상권", "R": "전통시장", "U": "관광특구"}
    labels = {"observed": "한 분기 이상 관측", "complete": "전 분기 공동 관측"}
    ax = counts.rename(index=names, columns=labels).plot.barh(
        figsize=(9, 4), color=["#b4c7c8", "#246b72"], width=0.75)
    ax.invert_yaxis()
    ax.set(xlabel="상권 수", ylabel="", title="커피·음료 매출·점포 공동 관측의 상권 유형별 범위")
    for bars in ax.containers:
        ax.bar_label(bars, padding=4)
    ax.margins(x=0.14)
    ax.legend(loc="lower right", frameon=False)
    ax.figure.tight_layout()
    return ax.figure


def timeline(decision, followup_end, checked_on):
    decision, followup_end, checked_on = map(pd.Timestamp, (decision, followup_end, checked_on))
    past_start, past_end = pd.Timestamp("2022-01-01"), pd.Timestamp("2023-12-31")
    followup_start = decision + pd.Timedelta(days=1)
    if not past_end + pd.DateOffset(years=1) <= decision < followup_end <= pd.Timestamp("2025-12-31"):
        raise ValueError("2022~2023년 개업 추적을 마친 뒤, 2025년 안의 후속 기간을 선택하세요.")
    last_observable = min(followup_end, checked_on - pd.DateOffset(years=1))
    return {
        "past_start": past_start, "past_end": past_end, "decision": decision,
        "followup_start": followup_start, "followup_end": followup_end,
        "first_due": followup_start + pd.DateOffset(years=1),
        "last_due": followup_end + pd.DateOffset(years=1),
        "checked_on": checked_on,
        "eligible_opening_days": max(0, (last_observable - followup_start).days + 1),
        "pending_opening_days": (followup_end - max(last_observable, decision)).days,
    }


def permit_date_coverage(root, dates):
    samples = manifest(root, "coffee-permit-sample-v1")
    counts = []
    for source, entry in samples["files"].items():
        path = checked_file(root / "data/raw", entry)
        data = json.loads(path.read_text(encoding="utf-8"))[entry["service"]]
        if data["RESULT"]["CODE"] != "INFO-000" or len(data["row"]) != samples["requested_rows"]:
            raise ValueError(f"표본 응답 불일치 · {source}")
        opened = pd.to_datetime(pd.DataFrame(data["row"]).APVPERMYMD.str.strip(),
                                format="%Y-%m-%d", errors="raise")
        counts.append({
            "source": source, "sample_rows": len(opened),
            "past_period_rows": opened.between(dates["past_start"], dates["past_end"]).sum(),
            "followup_period_rows": opened.between(dates["followup_start"], dates["followup_end"]).sum(),
        })
    return pd.DataFrame(counts)


def plot_coverage(counts):
    labels = {
        "joint_same_metadata": "공동 관측 · 두 목록의 이름·면적 일치",
        "joint_other_metadata": "공동 관측 · 목록 대조 조건 미충족",
        "missing_joint": "공동 관측 제외",
    }
    ax = counts[list(labels)].rename(columns=labels).plot.bar(
        stacked=True, figsize=(12, 4.5), color=["#246b72", "#74a7aa", "#cbcbd3"], width=0.72,
    )
    ax.set(xlabel="서울 골목상권 커피·음료 기준 분기 (연도 + 분기)", ylabel="상권 수",
           title="분기별 매출·점포 공동 관측과 참고 목록 대조")
    if "20241" in counts.index:
        ax.axvline(counts.index.get_loc("20241") - 0.5, color="#773d38", linestyle="--")
    ax.tick_params(axis="x", rotation=35)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.25), ncols=3, frameon=False)
    ax.figure.tight_layout()
    return ax.figure


def plot_timeline(dates):
    fig, ax = plt.subplots(figsize=(11, 3.4), layout="constrained")
    intervals = [
        ("과거 개업", "past_start", "past_end"),
        ("이후 개업", "followup_start", "followup_end"),
        ("이후 개업의 12개월 도달", "first_due", "last_due"),
    ]
    for pos, (label, start, end) in enumerate(intervals):
        ax.hlines(pos, dates[start], dates[end], linewidth=7, color="#246b72")
    ax.axvline(dates["decision"], color="#773d38", linestyle="--", label="가정한 판단일")
    ax.axvline(dates["checked_on"], color="#525c70", linestyle=":", label="자료 점검일")
    ax.set(yticks=range(len(intervals)), yticklabels=[item[0] for item in intervals],
           ylim=(-0.5, 2.5), title="개업 집단과 12개월 추적의 달력 범위")
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(1, 7)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.invert_yaxis()
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.38), ncols=2, frameon=False)
    return fig
