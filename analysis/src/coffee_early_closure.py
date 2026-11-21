"""Audit Seoul coffee shop permits and compare recorded early closures."""

from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from analysis.src.coffee_boundary_audit import checked_file
from analysis.src.coffee_location_scope import audit_indicators
from analysis.src.demand_validation_readiness import SALES, STORES, read_statistics

PERMIT_FIELDS = {
    "허가(신고)번호": "permit", "시군구코드": "district_id", "업종명": "industry",
    "업태명": "type", "허가신고일": "opened", "폐업일자": "closed",
    "폐업구분": "closure_reason", "폐업사유": "closure_detail", "행정동명": "dong",
    "소재지도로명": "address", "소재지시작일": "address_start",
    "영업자시작일": "operator_start", "조건부허가종료일": "conditional_end",
}
METRICS = ["transactions", "sales_won", "opening_pct", "closure_pct"]


def load_manifest(root):
    return json.loads((root / "evals/early-closure-v1.json").read_text(encoding="utf-8"))


def load_file(root, spec, name):
    return checked_file(root / "data/raw", spec["files"][name])


def read_permits(root, spec, year):
    raw = pd.read_csv(load_file(root, spec, f"food-{year}.csv"), encoding=spec["encoding"],
                      usecols=PERMIT_FIELDS.keys(), dtype="string").rename(columns=PERMIT_FIELDS)
    raw = raw.apply(lambda column: column.str.strip().replace("", pd.NA))
    selected = raw.loc[raw.industry.eq("휴게음식점") & raw.type.eq("커피숍")].copy()
    selected["district"] = selected.address.str.extract(r"^서울특별시\s+([^\s]+구)\s+")[0]
    # A duplicated permit with different dong labels may still be counted at district level.
    fields = ["opened", "closed", "district_id", "district", "address", "address_start",
              "operator_start", "closure_reason", "closure_detail", "conditional_end"]
    repeated = selected.loc[selected.permit.notna() & selected.permit.duplicated(keep=False)]
    counts = repeated.groupby("permit")[fields + ["dong"]].nunique(dropna=False)
    conflicts = counts.index[counts[fields].gt(1).any(axis=1)]
    ambiguous_dongs = counts.index[counts.dong.gt(1)]
    selected.loc[selected.permit.isin(ambiguous_dongs), "dong"] = pd.NA
    unique = selected.dropna(subset=["permit"]).drop_duplicates("permit").copy()
    unique["status"] = "eligible"
    for field in ["opened", "closed", "address_start", "operator_start"]:
        source = unique[field]
        unique[field] = pd.to_datetime(source, format="%Y%m%d", errors="coerce")
        if field in {"opened", "closed"}:
            unique.loc[source.notna() & unique[field].isna(), "status"] = "invalid_date"
    unique.loc[unique.opened.isna() | unique.closed.lt(unique.opened)
               | (unique.closure_reason.notna() & unique.closed.isna()), "status"] = "invalid_date"
    unique.loc[unique.permit.isin(conflicts), "status"] = "conflicting_permit"
    unique.loc[unique.status.eq("eligible") & (
        unique.conditional_end.notna() | unique.closure_detail.str.contains("조건부기간", na=False)
        | unique.closure_reason.eq("전출").fillna(False)), "status"] = "conditional_or_transfer"
    # Match year, season, and follow-up across the selected cohorts.
    end = pd.Timestamp(f"{year}-07-31")
    unique.loc[unique.status.eq("eligible") & ~unique.opened.between(f"{year}-01-01", end),
               "status"] = "outside_jan_jul"
    unique["cohort"] = year
    unique["stable_location"] = (unique.address_start.eq(unique.opened)
                                 & unique.district.notna()
                                 & unique.district_id.eq(unique.permit.str[:7]).fillna(False))
    diagnostics = {
        "file_rows": len(raw), "coffee_rows": len(selected), "missing_id_rows": selected.permit.isna().sum(),
        "duplicate_extra_rows": selected.permit.notna().sum() - len(unique),
        "ambiguous_dong_permits": len(ambiguous_dongs), "unique_permits": len(unique),
    }
    return unique, diagnostics


def classify(permits, cutoff, months):
    cutoff = pd.Timestamp(cutoff)
    term = permits.opened + pd.DateOffset(months=months)
    results = permits.assign(last_observation=term, early=permits.closed.le(term))
    results.loc[results.status.eq("eligible") & term.gt(cutoff), "status"] = "incomplete_followup"
    results.loc[results.status.eq("eligible") & permits.closed.gt(cutoff), "status"] = "closure_after_cutoff"
    return results


def district_reference(path):
    import shapefile

    with ZipFile(path) as archive:
        dbf, = [name for name in archive.namelist() if name.endswith(".dbf")]
        cpg, = [name for name in archive.namelist() if name.endswith(".cpg")]
        with shapefile.Reader(dbf=BytesIO(archive.read(dbf)), encoding=archive.read(cpg).decode().strip()) as reader:
            records = [(row["SIGNGU_CD"], row["SIGNGU_NM"]) for row in reader.records()]
    return pd.Series(dict(records), name="district")


def normalize_dong(values):
    return values.str.replace(r"\s+", "", regex=True).str.replace(r"제(?=[0-9])", "", regex=True)


def prior_indicators(root, spec, year, districts):
    quarter = (f"{year - 1}2",)
    sales = read_statistics(load_file(root, spec, f"sales-{year-1}.zip"), spec["encoding"], quarter, "CS100010", SALES)
    stores = read_statistics(load_file(root, spec, f"stores-{year-1}.zip"), spec["encoding"], quarter, "CS100010", STORES)
    return combine_prior_statistics(sales, stores, districts)


def combine_prior_statistics(sales, stores, districts):
    metrics = sales.join(stores, how="outer").reset_index()
    metrics["name"] = metrics.sales_name.combine_first(metrics.store_name)
    valid = audit_indicators(metrics)
    metrics[METRICS] = metrics[METRICS].where(valid[METRICS].eq("표시 가능"))
    metrics["district"] = metrics.area.str[:5].map(districts)
    metrics["dong_key"] = normalize_dong(metrics.name)
    keys = ["district", "dong_key"]
    return metrics.dropna(subset=keys).loc[~metrics.duplicated(keys, keep=False)]


def grouped_rates(data, by):
    counts = data.groupby(by).early.agg(closed="sum", total="size")
    counts["rate"] = counts.closed / counts.total
    z = 1.95996398454
    denom = 1 + z**2 / counts.total
    mid = (counts.rate + z**2 / (2 * counts.total)) / denom
    half = z * np.sqrt(counts.rate * (1 - counts.rate) / counts.total +
                       z**2 / (4 * counts.total**2)) / denom
    return counts.assign(lower=(mid - half).clip(0, 1), upper=(mid + half).clip(0, 1))


def link_prior_indicators(permits, indicators):
    keys = ["district", "dong_key"]
    stores = permits.loc[permits.stable_location & permits.dong.notna()].copy()
    stores["dong_key"] = normalize_dong(stores.dong)
    return stores.merge(indicators[keys + ["area", *METRICS]], on=keys, how="left", validate="many_to_one")


def compare_indicators(stores, indicators):
    rows = []
    for metric in METRICS:
        low, high = indicators[metric].quantile([0.25, 0.75])
        if pd.isna(low) or low == high:
            continue
        for group, subset in [("Lower", stores.loc[stores[metric].le(low)]),
                              ("Upper", stores.loc[stores[metric].ge(high)])]:
            rows.append({"indicator": metric, "group": group, "value_cutoff": float(low if group == "Lower" else high),
                         "closed": int(subset.early.sum()), "total": len(subset), "dongs": subset.area.nunique(),
                         "with_value": stores[metric].notna().sum()})
    result = pd.DataFrame(rows)
    result["rate"] = result.closed.div(result.total.where(result.total.gt(0)))
    return result
