"""Audit which Seoul coffee location indicators can be used in a map prototype."""

import json

import pandas as pd

SALES_FIELDS = {
    "기준_년분기_코드": "quarter", "상권_구분_코드": "area_type", "상권_코드": "area",
    "서비스_업종_코드": "industry", "상권_코드_명": "sales_name",
    "당월_매출_금액": "sales_won", "당월_매출_건수": "transactions",
}
STORE_FIELDS = {
    "stdr_yyqu_cd": "quarter", "trdar_se_cd": "area_type", "trdar_cd": "area",
    "svc_induty_cd": "industry", "trdar_cd_nm": "store_name",
    "stor_co": "ordinary", "similr_induty_stor_co": "stores", "frc_stor_co": "franchise",
    "opbiz_stor_co": "openings", "clsbiz_stor_co": "closures",
    "opbiz_rt": "opening_pct", "clsbiz_rt": "closure_pct",
}
SALES_METRICS = ["sales_won", "transactions"]
STORE_COUNTS = ["stores", "openings", "closures"]
RATE_METRICS = ["opening_pct", "closure_pct"]


def read_scope_source(root, spec, source):
    from analysis.src.coffee_boundary_audit import checked_file

    entry = spec["sources"][source]
    path = checked_file(root / "data/raw/seoul-quarter-files/d7-2025-v1",
                        {**entry, "file": entry["archive"]})
    columns = SALES_FIELDS if source == "sales" else STORE_FIELDS
    rows = pd.read_csv(path, encoding="cp949", usecols=columns.keys(), dtype=str).rename(columns=columns)
    if rows.quarter.value_counts().to_dict() != entry["rows"]:
        raise ValueError(f"원본 분기별 행 수 불일치 · {path.name}")
    selected = rows.loc[rows.area_type.eq(spec["area_type"]) & rows.industry.eq(spec["industry"])].copy()
    name = f"{'store' if source == 'stores' else 'sales'}_name"
    selected[name] = selected[name].str.replace(r"\s+", "", regex=True)
    if selected[["area", name]].isna().any().any() or selected[name].eq("").any():
        raise ValueError(f"상권 코드 또는 이름 결측 · {path.name}")
    for metric in list(columns.values())[5:]:
        if not selected[metric].dropna().str.fullmatch("[0-9]+").all():
            raise ValueError(f"유효하지 않은 값 · {path.name} {metric}")
        selected[metric] = selected[metric].astype("Int64")
    return selected.drop(columns=["industry", "area_type"]).set_index(
        ["quarter", "area"], verify_integrity=True
    )


def load_location_scope(root):
    from analysis.src.coffee_boundary_audit import read_list, read_reference

    spec = json.loads((root / "evals/d7-quarter-input-v1.json").read_text(encoding="utf-8"))
    boundary = json.loads((root / "evals/coffee-boundary-v1.json").read_text(encoding="utf-8"))
    raw = root / "data/raw"
    areas = read_list(raw, boundary["lists"]["v4"])
    reference = read_reference(raw, boundary["reference"])
    reference["name"] = reference.name.str.replace(r"\s+", "", regex=True)
    polygon = reference.geometry.map(
        lambda geometry: geometry.geom_type in {"Polygon", "MultiPolygon"}
        and not geometry.is_empty and geometry.is_valid
    )
    areas["reference_match"] = areas.name.eq(reference.name.reindex(areas.index))
    areas["reference_polygon"] = areas.reference_match & areas.index.isin(polygon[polygon].index)

    # Keep all v4 codes, including those absent from both statistics.
    grid = pd.MultiIndex.from_product([spec["quarters"], areas.index], names=["quarter", "area"])
    sales = read_scope_source(root, spec, "sales")
    stores = read_scope_source(root, spec, "stores")
    outside = pd.concat([frame.index.difference(grid).to_frame(index=False).assign(source=source)
                         for source, frame in [("sales", sales), ("stores", stores)]], ignore_index=True)
    panel = pd.DataFrame(index=grid).join(areas, on="area").join(sales).join(stores)
    composition = panel[["ordinary", "stores", "franchise"]].dropna()
    if not composition.stores.eq(composition.ordinary + composition.franchise).all():
        raise ValueError("전체 점포 수와 일반·프랜차이즈 점포 수의 합계가 다릅니다.")
    return panel, outside, reference.geometry


def audit_indicators(rows):
    statuses = pd.DataFrame(index=rows.index)
    for metric in SALES_METRICS + STORE_COUNTS + RATE_METRICS:
        name = rows.sales_name if metric in SALES_METRICS else rows.store_name
        status = pd.Series("표시 가능", index=rows.index)
        if metric in RATE_METRICS:
            count = rows.openings if metric == "opening_pct" else rows.closures
            denominator = rows.stores
            # Integer arithmetic rounds a nonnegative percentage half up.
            rounded = (200 * count + denominator) // (2 * denominator.where(denominator.gt(0)))
            status.loc[rows[metric].ne(rounded).fillna(False)] = "산식 대조 불일치"
            status.loc[rows[metric].gt(100).fillna(False)] = "100% 초과"
            status.loc[denominator.eq(0).fillna(False)] = "분모 0"
            status.loc[count.isna() | denominator.isna()] = "원본 값 결측"
        status.loc[rows[metric].isna()] = "원본 값 결측"
        status.loc[name.ne(rows.name).fillna(False)] = "이름 불일치"
        status.loc[name.isna()] = "원본 행 없음"
        statuses[metric] = status
    return statuses


def audit_coverage(panel, statuses):
    valid = statuses.eq("표시 가능")
    coverage = valid.add_suffix("_table")
    for metric in valid.columns:
        coverage[f"{metric}_map"] = valid[metric] & panel.reference_polygon
    coverage["sales_closure_table"] = valid.sales_won & valid.closure_pct
    coverage["sales_closure_map"] = coverage.sales_closure_table & panel.reference_polygon
    coverage["all_metrics_table"] = valid.all(axis=1)
    coverage["all_metrics_map"] = coverage.all_metrics_table & panel.reference_polygon
    coverage["reference_polygon"] = panel.reference_polygon
    return coverage.groupby(level="quarter").sum().assign(
        candidates=panel.groupby(level="quarter").size()
    )
