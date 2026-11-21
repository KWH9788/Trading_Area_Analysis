"""Audit candidate inputs while keeping evaluation transactions out of the analysis."""

import csv
from io import BytesIO, TextIOWrapper
import json
from pathlib import Path
from zipfile import ZipFile

import matplotlib.pyplot as plt
import pandas as pd

from analysis.src.coffee_boundary_audit import checked_file
from analysis.src.coffee_location_scope import audit_indicators


KEYS = {"기준_년분기_코드": "quarter", "행정동_코드": "area", "서비스_업종_코드": "industry"}
SALES = {"행정동_코드_명": "sales_name", "당월_매출_건수": "transactions", "당월_매출_금액": "sales_won"}
STORES = {"행정동_코드_명": "store_name", "유사_업종_점포_수": "stores",
          "개업_점포_수": "openings", "폐업_점포_수": "closures",
          "개업_율": "opening_pct", "폐업_률": "closure_pct"}
LABELS = {"transactions": "거래 건수", "sales_won": "추정매출", "stores": "점포 수",
          "opening_pct": "개업률", "closure_pct": "폐업률"}
SELECTION_QUARTERS = ("20241", "20242", "20243")


def input_manifest(root):
    return json.loads((root / "evals/seoul-demand-validation-v1.json").read_text(encoding="utf-8"))


def read_statistics(path, encoding, quarters, industry, fields):
    columns = KEYS | fields
    rows = pd.read_csv(path, encoding=encoding, dtype=str, usecols=list(columns)).rename(columns=columns)
    rows = rows.loc[rows.industry.eq(industry) & rows.quarter.isin(quarters)].drop(columns="industry")
    name, *measures = fields.values()
    rows[name] = rows[name].str.replace(r"\s+", "", regex=True)
    if set(rows.quarter) != set(quarters) or rows[["area", name]].isna().any().any() or rows[name].eq("").any():
        raise ValueError(f"업종·분기 또는 행정동 식별값 확인 필요 · {path.name}")
    for column in measures:
        values = rows[column]
        if not values.dropna().str.fullmatch(r"[0-9]+").all():
            raise ValueError(f"수치 값 확인 필요 · {path.name} · {column}")
        rows[column] = values.astype("Int64")
    return rows.set_index(["quarter", "area"], verify_integrity=True)


def read_areas(path, expected_crs):
    from pyproj import CRS
    import shapefile
    from shapely.geometry import shape

    with ZipFile(path) as archive:
        files = {Path(name).suffix: archive.read(name) for name in archive.namelist()}
    crs = CRS.from_wkt(files[".prj"].decode("ascii"))
    if crs.to_authority() != tuple(expected_crs.split(":")):
        raise ValueError("행정동 경계 좌표계 불일치")
    records = []
    with shapefile.Reader(shp=BytesIO(files[".shp"]), shx=BytesIO(files[".shx"]),
                          dbf=BytesIO(files[".dbf"]), encoding=files[".cpg"].decode("ascii")) as reader:
        for row in reader.iterShapeRecords():
            geometry = shape(row.shape.__geo_interface__)
            valid = geometry.geom_type in {"Polygon", "MultiPolygon"} and geometry.is_valid and not geometry.is_empty
            records.append((row.record["ADSTRD_CD"], "".join(row.record["ADSTRD_NM"].split()), valid))
    return pd.DataFrame(records, columns=["area", "name", "reference_polygon"]).set_index(
        "area", verify_integrity=True
    )


def audit_inputs(root, quarters, industry):
    if not quarters or tuple(sorted(set(quarters))) != tuple(quarters) or not set(quarters).issubset(SELECTION_QUARTERS):
        raise ValueError("선정 자료의 범위는 2024년 1~3분기입니다.")
    info = input_manifest(root)
    raw = root / "data/raw"
    areas = read_areas(checked_file(raw, info["areas"]), info["areas"]["crs"])
    sales = read_statistics(checked_file(raw, info["sales"]), info["encoding"], quarters, industry, SALES)
    stores = read_statistics(checked_file(raw, info["stores"]), info["encoding"], quarters, industry, STORES)
    grid = pd.MultiIndex.from_product([quarters, areas.index], names=["quarter", "area"])
    outside = sales.index.union(stores.index).difference(grid)
    panel = pd.DataFrame(index=grid).join(areas, on="area").join(sales).join(stores)
    statuses = audit_indicators(panel)
    valid = statuses[list(LABELS)].eq("표시 가능")
    valid["all_core"] = valid.all(axis=1)
    mapped = valid.mul(panel.reference_polygon, axis=0)
    coverage = mapped.groupby(level="quarter").sum()
    return panel, statuses, coverage, valid, outside


def audit_publication_files(root):
    info = input_manifest(root)
    rows = []
    for source in ("sales", "stores", "outcomes"):
        entry = info[source]
        with ZipFile(checked_file(root / "data/raw", entry)) as archive:
            member, = archive.infolist()
            internal_date = "-".join(f"{part:02d}" for part in member.date_time[:3])
            with archive.open(member) as stream:
                header = next(csv.reader(TextIOWrapper(stream, encoding=info["encoding"])))
        if source == "outcomes" and not (KEYS.keys() | SALES.keys()).issubset(header):
            raise ValueError("평가 ZIP의 거래 필드 확인 필요")
        rows.append((source, entry["catalog_updated"], internal_date, entry["downloaded_at"]))
    return pd.DataFrame(rows, columns=["source", "catalog_updated", "member_date", "downloaded_at"])


def observed_population_fields(root):
    entry = input_manifest(root)["realtime_sample"]
    path = checked_file(root / "data/raw", entry)
    observation, = json.loads(path.read_text(encoding="utf-8"))["CITYDATA"]["LIVE_PPLTN_STTS"]
    return observation["AREA_CD"], observation["PPLTN_TIME"], sorted(key for key in observation if "RATE" in key)


def plot_input_coverage(coverage, reference_count):
    labels = LABELS | {"all_core": "다섯 지표 모두"}
    ax = coverage.rename(columns=labels).T.plot.barh(figsize=(9, 4.5), width=0.78)
    ax.axvline(reference_count, color="#66706e", linestyle="--", label=f"참고 경계 목록 {reference_count}개 동")
    ax.set(title="선정 예행 자료의 행정동별 지표 표시 범위", xlabel="동 수", ylabel="")
    ax.set_xlim(0, reference_count * 1.08)
    ax.invert_yaxis()
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.13), ncols=4, frameon=False)
    ax.figure.tight_layout()
    return ax.figure
