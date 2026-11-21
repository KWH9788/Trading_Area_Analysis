"""Compare Seoul's reference geometry and published area lists with quarterly data."""

from hashlib import file_digest
from io import BytesIO
from pathlib import Path
import re
from zipfile import ZipFile

import pandas as pd


def checked_file(raw, entry):
    path = raw / entry["file"]
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != entry["sha256"]:
            raise ValueError(f"입력 해시 불일치 · {path}")
    return path


def read_list(raw, entry, *, include_district=False):
    from pypdf import PdfReader

    pdf = PdfReader(checked_file(raw, entry))
    text = "\n".join(page.extract_text() for page in pdf.pages)
    records = []
    # v3 wraps some names onto separate lines. Split by serial number and district first.
    for row in re.split(r"(?m)^\s*\d+[ \t]+(?=\S+구[ \t])", text):
        code = re.search(r"\b311\d{4}\b", row)
        if code is None:
            continue
        fields = re.match(r"\s+(.+?)\s+골목상권\s+([\d,]+)[ \t]*(?:\n|$)", row[code.end():], re.S)
        if fields is None:
            raise ValueError(f"골목상권 PDF 행 해석 실패 · {code.group()}")
        name, area = fields.groups()
        district = row.split(maxsplit=1)[0]
        records.append((code.group(), "".join(name.split()), int(area.replace(",", "")), district))
    if len(records) != entry["alley_rows"]:
        raise ValueError(f"골목상권 PDF 행 수 불일치 · {entry['file']}")
    areas = pd.DataFrame(records, columns=["area", "name", "area_m2", "district"])
    columns = ["area", "name", "area_m2", "district"] if include_district else ["area", "name", "area_m2"]
    return areas[columns].set_index("area", verify_integrity=True)


def read_reference(raw, entry, area_types=("A",)):
    from pyproj import CRS
    import shapefile
    from shapely.geometry import shape

    with ZipFile(checked_file(raw, entry)) as archive:
        files = {Path(name).suffix: archive.read(name) for name in archive.namelist()}
    if CRS.from_wkt(files[".prj"].decode("ascii")).to_authority() != ("EPSG", "5181"):
        raise ValueError("기준 도형의 좌표계는 EPSG:5181이어야 합니다.")
    records = []
    with shapefile.Reader(shp=BytesIO(files[".shp"]), shx=BytesIO(files[".shx"]),
                          dbf=BytesIO(files[".dbf"]), encoding=files[".cpg"].decode("ascii")) as reader:
        for item in reader.iterShapeRecords():
            record = item.record
            if record["TRDAR_SE_C"] in area_types:
                records.append((
                    record["TRDAR_CD"], record["RELM_AR"], shape(item.shape.__geo_interface__),
                    record["TRDAR_CD_N"], record["TRDAR_SE_C"],
                ))
    columns = ["area", "area_m2", "geometry", "name", "area_type"]
    return pd.DataFrame(records, columns=columns).set_index("area", verify_integrity=True)


def audit_window(panel, lists, start, end, version):
    quarters = sorted(panel.quarter.unique())
    if start not in quarters or end not in quarters or start > end:
        raise ValueError("20231~20254 중 실제 분기 코드를 순서대로 선택하세요.")
    selected = [quarter for quarter in quarters if start <= quarter <= end]
    window = panel.loc[panel.quarter.isin(selected)].copy()
    # A full grid reveals both missing values and keys absent from both sources.
    grid = pd.MultiIndex.from_product([selected, sorted(window.area.unique())], names=["quarter", "area"])
    rows = window.set_index(["quarter", "area"]).reindex(grid)
    rows["sales_row_present"] = rows.sales_name.notna()
    rows["stores_row_present"] = rows.store_name.notna()
    rows["observations_complete"] = rows.joint.eq(True)
    area_stats = rows.groupby(level="area").agg(
        joint_quarters=("observations_complete", "sum"), observed_names=("sales_name", "nunique")
    )
    area_stats["complete"] = area_stats.joint_quarters.eq(len(selected)) & area_stats.observed_names.eq(1)
    area_stats["in_selected_list"] = area_stats.index.isin(lists[version].index)
    area_stats["screening_candidate"] = area_stats.complete & area_stats.in_selected_list
    rows = rows.reset_index().merge(
        area_stats[["complete", "in_selected_list", "screening_candidate"]], on="area", validate="many_to_one"
    )
    return rows, area_stats
