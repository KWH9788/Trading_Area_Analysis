"""Reproduce D11 descriptive comparisons from the verified D7 files, offline."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import subprocess

import pandas as pd

from evals.check_d7_quarter import MANIFEST, read_source

ROOT = Path(__file__).resolve().parents[2]
VERSION = "d7-quarter-input-v1"
AREAS = ("3110002", "3110003")
QUARTERS = ("20251", "20252", "20253", "20254")
INDUSTRY = "CS100010"
FIELDS = {
    "sales": {"sales_won": "THSMON_SELNG_AMT", "transactions": "THSMON_SELNG_CO"},
    "stores": {"total_stores": "SIMILR_INDUTY_STOR_CO", "general_stores": "STOR_CO", "franchise_stores": "FRC_STOR_CO"},
}
METRICS = ("sales_won", "transactions", "total_stores")


def load_comparison(raw_dir=ROOT / "data/raw/seoul-quarter-files/d7-2025-v1", *, manifest_path=MANIFEST):
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    if manifest["version"] != VERSION:
        raise ValueError("D11 requires d7-quarter-input-v1")
    selected, checks = {}, {}
    for source in FIELDS:
        rows, checks[source] = read_source(Path(raw_dir), manifest, source)
        selected.update(rows)
    rows = []
    for area in AREAS:
        for quarter in QUARTERS:
            row = {"area_code": area, "area_name": manifest["areas"][area], "quarter": quarter, "industry_code": INDUSTRY}
            for source, fields in FIELDS.items():
                raw = selected[(source, quarter, area, INDUSTRY)][0]
                row.update({name: raw[field] for name, field in fields.items()})
            rows.append(row)
    frame = pd.DataFrame(rows).astype({name: "Int64" for fields in FIELDS.values() for name in fields})
    frame.attrs = {"input_version": VERSION, "sources": manifest["sources"], "source_checks": checks,
                   "manifest_sha256": hashlib.sha256(Path(manifest_path).read_bytes()).hexdigest()}
    return frame


def build_tables(frame):
    fields = [name for source in FIELDS.values() for name in source]
    required = ["area_code", "area_name", "quarter", "industry_code", *fields]
    if not set(required).issubset(frame.columns) or frame[required].isna().any().any():
        raise ValueError("Required keys or metrics are missing")
    expected = {(area, quarter, INDUSTRY) for area in AREAS for quarter in QUARTERS}
    actual = list(frame[["area_code", "quarter", "industry_code"]].itertuples(index=False, name=None))
    if len(actual) != len(expected) or set(actual) != expected:
        raise ValueError("Expected exactly two areas, four common quarters and the specified industry")
    if any(not pd.api.types.is_integer_dtype(frame[name]) or (frame[name] < 0).any() for name in fields):
        raise ValueError("Metrics must be nonnegative integers")
    if not frame["total_stores"].eq(frame["general_stores"] + frame["franchise_stores"]).all():
        raise ValueError("Store components must sum to the total")
    values = frame.sort_values(["area_code", "quarter"]).reset_index(drop=True).copy()
    for name in METRICS:
        previous = values.groupby("area_code", sort=False)[name].shift()
        values[name + "_change"] = values[name] - previous
        values[name + "_change_pct"] = 100 * values[name + "_change"] / previous.mask(previous.eq(0))
        basis = pd.Series("available", index=values.index, dtype="string")
        basis.loc[previous.eq(0).fillna(False)] = "previous_zero"
        basis.loc[previous.isna()] = "no_previous_quarter"
        values[name + "_change_basis"] = basis
    total = values["total_stores"]
    values["franchise_share_pct"] = 100 * values["franchise_stores"] / total.mask(total.eq(0))
    values["franchise_share_basis"] = total.eq(0).map({True: "zero_total", False: "available"})
    values["franchise_share_change_pp"] = values.groupby("area_code")["franchise_share_pct"].diff()
    a, b = (values.loc[values.area_code.eq(area)].set_index("quarter") for area in AREAS)
    gaps = pd.DataFrame({"quarter": QUARTERS})
    for name in METRICS:
        gaps[name + "_a_minus_b"] = (a[name] - b[name]).to_numpy()
    sign = lambda series: (series > 0).astype(int) - (series < 0).astype(int)
    gaps["sales_transactions_same_direction"] = sign(gaps.sales_won_a_minus_b).eq(sign(gaps.transactions_a_minus_b))
    changes = values.loc[values.sales_won_change.notna(), ["area_code", "quarter", "sales_won_change", "transactions_change"]].copy()
    changes["same_direction"] = sign(changes.sales_won_change).eq(sign(changes.transactions_change))
    summary = []
    for area, group in values.groupby("area_code", sort=True):
        for metric in METRICS:
            series = group[metric]
            summary.append({"area_code": area, "metric": metric, "n_quarters": len(series),
                            "min": int(series.min()), "median": float(series.median()), "max": int(series.max())})
    return {"quarterly": values, "within_quarter": gaps, "change_directions": changes,
            "descriptive": pd.DataFrame(summary)}


def plot_comparison(values, output_dir):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import font_manager, pyplot as plt
    from matplotlib.ticker import MaxNLocator

    available = {font.name for font in font_manager.fontManager.ttflist}
    font = next((name for name in ("AppleGothic", "Malgun Gothic", "NanumGothic", "Noto Sans CJK KR") if name in available), None)
    if font is None:
        raise ValueError("Install a Korean font such as NanumGothic before rendering the figures")
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    colors = ("#254CB5", "#147D78")
    style = {"font.family": font, "axes.unicode_minus": False, "axes.spines.top": False,
             "axes.spines.right": False, "axes.titleweight": "bold", "font.size": 11}
    with plt.rc_context(style):
        figure, axes = plt.subplots(2, 1, figsize=(10, 8), layout="constrained")
        for axis, metric, scale, title, unit in (
            (axes[0], "sales_won", 1_000_000, "분기 추정매출액", "백만 원"),
            (axes[1], "transactions", 1_000, "분기 매출 거래 건수", "천 건"),
        ):
            for area, color in zip(AREAS, colors):
                group = values.loc[values.area_code.eq(area)]
                axis.plot(range(1, 5), group[metric].astype(float) / scale, marker="o", linewidth=2.5,
                          label=group.area_name.iloc[0], color=color)
            axis.set(title=title, ylabel=unit, xticks=range(1, 5), xticklabels=["1분기", "2분기", "3분기", "4분기"], ylim=(0, None))
            axis.grid(axis="y", alpha=.2)
            axis.set_ylim(0, max(1, float(values[metric].max()) / scale * 1.25))
            axis.legend(frameon=False, loc="upper left")
        figure.suptitle("2025년 커피·음료 | 두 상권의 매출과 거래", fontsize=17, fontweight="bold")
        figure.supxlabel("출처: 서울 열린데이터광장 추정매출-상권 2025년 파일 · 각 상권 4분기 · 추정매출은 수익이 아님", fontsize=9)
        figure.savefig(output_dir / "quarterly-trends.png", dpi=170, metadata={"Software": "Trading Area Analysis D11"})
        plt.close(figure)

        figure, axes = plt.subplots(1, 2, figsize=(11, 5), layout="constrained", sharey=True)
        ymax = int(values.total_stores.max()) + 2
        for axis, area in zip(axes, AREAS):
            group = values.loc[values.area_code.eq(area)]
            axis.bar(range(1, 5), group.general_stores.astype(float), label="일반점포", color="#91B8D5", width=.6)
            axis.bar(range(1, 5), group.franchise_stores.astype(float), bottom=group.general_stores.astype(float),
                     label="프랜차이즈", color="#254CB5", width=.6)
            for quarter, total, share in zip(range(1, 5), group.total_stores, group.franchise_share_pct):
                text = f"{total}개\n비중 {share:.1f}%" if pd.notna(share) else f"{total}개\n분모 0"
                axis.text(quarter, total + .15, text, ha="center", fontsize=10)
            axis.set(title=group.area_name.iloc[0], xticks=range(1, 5), xticklabels=["1분기", "2분기", "3분기", "4분기"], ylim=(0, ymax))
            axis.yaxis.set_major_locator(MaxNLocator(integer=True))
            axis.grid(axis="y", alpha=.2)
            axis.set_axisbelow(True)
        axes[0].set_ylabel("점포 수 (개)")
        axes[0].legend(frameon=False, loc="upper left")
        figure.suptitle("점포 구성과 프랜차이즈 비중", fontsize=17, fontweight="bold")
        figure.supxlabel("출처: 서울 열린데이터광장 점포 2025년 파일 · 비중 분모: 같은 상권·분기의 전체 점포 수", fontsize=9)
        figure.savefig(output_dir / "stores-composition.png", dpi=170, metadata={"Software": "Trading Area Analysis D11"})
        plt.close(figure)
    return font


def write_outputs(frame, tables, output_dir):
    import matplotlib
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    font = plot_comparison(tables["quarterly"], output_dir)
    result = {"input": frame.attrs, "tables": {name: json.loads(table.to_json(orient="records", double_precision=15))
                                              for name, table in tables.items()}}
    numeric = output_dir / "tables.json"
    numeric.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    try:
        revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
                                           stderr=subprocess.DEVNULL).strip()
    except (FileNotFoundError, subprocess.CalledProcessError):
        revision = None  # A deployed source archive still has the code and input hashes.
    report = {"executed_utc": datetime.now(timezone.utc).isoformat(), "python": platform.python_version(),
              "pandas": pd.__version__, "matplotlib": matplotlib.__version__, "font": font, "randomness": "none",
              "git_revision": revision,
              "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "outputs_sha256": {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                                 for path in (numeric, output_dir / "quarterly-trends.png", output_dir / "stores-composition.png")}}
    (output_dir / "run.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data/raw/seoul-quarter-files/d7-2025-v1")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "workspace/d11")
    args = parser.parse_args()
    frame = load_comparison(args.raw_dir)
    tables = build_tables(frame)
    write_outputs(frame, tables, args.output_dir)
    print(f"Verified 16 source rows -> {len(frame)} area-quarter observations; outputs: {args.output_dir}")


if __name__ == "__main__":
    main()
