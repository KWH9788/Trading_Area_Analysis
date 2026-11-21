"""Write a PostgreSQL transaction to load the verified Seoul dong reference."""

import csv
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

from pyproj import CRS
import shapefile
from shapely.geometry import shape


ROOT = Path(__file__).resolve().parents[1]

DDL = r"""BEGIN;
SET LOCAL lock_timeout = '5s';
CREATE TABLE IF NOT EXISTS dong_raw.dong_boundaries (
    dong_code text PRIMARY KEY CHECK (dong_code ~ '^[0-9]{8}$'),
    dong_name text NOT NULL CHECK (dong_name <> ''),
    geometry_wkb bytea NOT NULL,
    source_attributes jsonb NOT NULL,
    source_epsg integer NOT NULL,
    catalog_updated date NOT NULL,
    source_sha256 text NOT NULL CHECK (source_sha256 ~ '^[0-9a-f]{64}$')
);
CREATE TEMP TABLE incoming_dong_boundaries (LIKE dong_raw.dong_boundaries INCLUDING ALL) ON COMMIT DROP;
COPY incoming_dong_boundaries FROM STDIN WITH (FORMAT CSV);
"""

FINISH = r"""\.
LOCK TABLE dong_raw.dong_boundaries IN SHARE ROW EXCLUSIVE MODE;
INSERT INTO dong_raw.dong_boundaries
SELECT * FROM incoming_dong_boundaries
ON CONFLICT (dong_code) DO NOTHING;
DO $$
BEGIN
    IF EXISTS (
        SELECT * FROM dong_raw.dong_boundaries
        EXCEPT
        SELECT * FROM incoming_dong_boundaries
    ) THEN
        RAISE EXCEPTION 'Existing dong reference differs from the selected archive';
    END IF;
END
$$;
GRANT SELECT ON dong_raw.dong_boundaries TO dashboard;
COMMIT;
"""


def boundary_rows():
    manifest = json.loads((ROOT / "evals/seoul-demand-validation-v1.json").read_text(encoding="utf-8"))
    source = manifest["areas"]
    raw = ROOT / "data/raw" / source["file"]
    with raw.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != source["sha256"]:
            raise ValueError(f"SHA-256 mismatch: {raw}")
        with ZipFile(stream) as archive:
            files = {Path(name).suffix: archive.read(name) for name in archive.namelist()}

    crs = CRS.from_wkt(files[".prj"].decode("ascii"))
    if crs.to_authority() != tuple(source["crs"].split(":")):
        raise ValueError("Boundary CRS differs from the manifest")
    source_epsg = crs.to_epsg()

    rows = []
    codes = set()
    with shapefile.Reader(
        shp=BytesIO(files[".shp"]),
        shx=BytesIO(files[".shx"]),
        dbf=BytesIO(files[".dbf"]),
        encoding=files[".cpg"].decode("ascii").strip(),
    ) as reader:
        for record in reader.iterShapeRecords():
            attributes = record.record.as_dict()
            code = attributes["ADSTRD_CD"]
            name = attributes["ADSTRD_NM"]
            geometry = shape(record.shape.__geo_interface__)
            if not re.fullmatch(r"[0-9]{8}", code) or code in codes or not name.strip():
                raise ValueError(f"Invalid or duplicate boundary key: {code}")
            if geometry.geom_type not in {"Polygon", "MultiPolygon"} or geometry.is_empty or not geometry.is_valid:
                raise ValueError(f"Invalid boundary polygon: {code}")
            codes.add(code)
            rows.append((code, name, "\\x" + geometry.wkb_hex, json.dumps(attributes, ensure_ascii=False),
                         source_epsg, source["catalog_updated"], source["sha256"]))
    if len(rows) != 425:
        raise ValueError(f"Expected 425 dong boundaries, found {len(rows)}")
    return rows


if __name__ == "__main__":
    rows = boundary_rows()
    sys.stdout.write(DDL)
    csv.writer(sys.stdout, lineterminator="\n").writerows(rows)
    sys.stdout.write(FINISH)
