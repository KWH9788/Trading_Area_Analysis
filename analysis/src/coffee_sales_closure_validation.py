"""Pair the published quarterly indicators and audit permit-sample coverage."""

import json
import math

import pandas as pd


def pair_sales_and_closures(panel, status, minimum_stores=1):
    rows = panel[["district", "name", "sales_won", "transactions", "stores",
                  "closures", "closure_pct", "reference_polygon"]].join(
        status[["sales_won", "closure_pct"]].add_suffix("_status")
    )
    sales = rows.sales_won_status.eq("표시 가능")
    closure = rows.closure_pct_status.eq("표시 가능")
    rows["comparison_status"] = "매출·폐업률 모두 제외"
    rows.loc[sales & ~closure, "comparison_status"] = "공표 폐업률 제외"
    rows.loc[~sales & closure, "comparison_status"] = "추정매출 제외"
    rows.loc[sales & closure, "comparison_status"] = "공동 관측"
    rows.loc[sales & closure & rows.stores.lt(minimum_stores), "comparison_status"] = "최소 점포 수 미달"

    paired = rows.loc[rows.comparison_status.eq("공동 관측")].copy()
    by_quarter = paired.groupby(level="quarter")
    paired["sales_median_won"] = by_quarter.sales_won.transform("median")
    paired["closure_median_pct"] = by_quarter.closure_pct.transform("median")
    paired["high_sales"] = paired.sales_won.gt(paired.sales_median_won)
    paired["high_closure"] = paired.closure_pct.gt(paired.closure_median_pct)
    return rows, paired


def summarize_pairs(paired):
    return paired.groupby(["quarter", "high_sales", "high_closure"]).size().unstack(
        ["high_sales", "high_closure"], fill_value=0,
    ).reindex(columns=pd.MultiIndex.from_product(
        [[False, True], [False, True]], names=["high_sales", "high_closure"],
    ), fill_value=0)


def audit_permit_samples(raw, manifest, geometry):
    from pyproj import Transformer
    from shapely import Point, STRtree

    from analysis.src.coffee_boundary_audit import checked_file

    # Use the national catalog's CRS for this reference-only coordinate check.
    transform = Transformer.from_crs(5174, 5181, always_xy=True)
    index = STRtree(geometry)
    summaries = []
    categories = []
    latest_opening = pd.Timestamp(manifest["checked_on"]) - pd.DateOffset(months=12)
    fields = ("OPNSFTEAMCODE", "MGTNO", "APVPERMYMD", "DCBYMD",
              "TRDSTATEGBN", "UPTAENM", "X", "Y", "UPDATEDT")
    for kind, entry in manifest["files"].items():
        payload = json.loads(checked_file(raw, entry).read_bytes())[entry["service"]]
        records = payload["row"]
        if payload["RESULT"]["CODE"] != "INFO-000" or len(records) != manifest["requested_rows"]:
            raise ValueError(f"공개 표본 응답 또는 행 수 불일치 · {kind}")
        rows = pd.DataFrame(records, columns=fields).astype("string").apply(
            lambda values: values.str.strip()
        ).replace("", pd.NA)
        permits = rows.dropna(subset=["OPNSFTEAMCODE", "MGTNO"])
        permit_date = pd.to_datetime(rows.APVPERMYMD, format="%Y-%m-%d", errors="coerce")
        closure_date = pd.to_datetime(rows.DCBYMD, format="%Y-%m-%d", errors="coerce")
        coordinates = rows[["X", "Y"]].apply(pd.to_numeric, errors="coerce").astype(float)
        matches = []
        for x, y in coordinates.itertuples(index=False, name=None):
            if math.isfinite(x) and math.isfinite(y):
                matches.append(len(index.query(Point(*transform.transform(x, y)), predicate="covered_by")))
        summaries.append({
            "kind": kind,
            "reported_total": payload["list_total_count"],
            "sample": len(rows),
            "unique_keys": len(permits.drop_duplicates(["OPNSFTEAMCODE", "MGTNO"])),
            "permit_dates": permit_date.notna().sum(),
            "closure_dates": closure_date.notna().sum(),
            "closure_before_permit": closure_date.lt(permit_date).sum(),
            "calendar_12_months": permit_date.le(latest_opening).sum(),
            "status_values": rows.TRDSTATEGBN.notna().sum(),
            "industry_values": rows.UPTAENM.notna().sum(),
            "update_values": rows.UPDATEDT.notna().sum(),
            "coordinates": len(matches),
            "no_polygon": matches.count(0),
            "one_polygon": matches.count(1),
            "many_polygons": sum(count > 1 for count in matches),
        })
        categories.append(rows.UPTAENM.value_counts().rename("sample").rename_axis("industry").reset_index()
                          .assign(kind=kind))
    return pd.DataFrame(summaries).set_index("kind"), pd.concat(categories, ignore_index=True)
