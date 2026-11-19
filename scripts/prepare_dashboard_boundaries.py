"""Create the two dashboard reference boundaries from Seoul City's OA-15560 ZIP."""

import argparse
import hashlib
import json
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import shapefile
from pyproj import CRS, Transformer
from shapely.geometry import Point, mapping, shape
from shapely.geometry.polygon import orient
from shapely.ops import transform


SOURCE_SHA256 = "38bb8fab4e45a1171af4989cd7fa1275f68e5d644aa770f5431ce7ccc38384dd"
METADATA_URL = "https://data.seoul.go.kr/dataList/OA-15560/F/1/datasetView.do"
EXPECTED = {
    "3110002": ("독립문역 1번", "종로구", "무악동", 31531),
    "3110003": ("세검정초등학교", "종로구", "부암동", 191570),
}


def read_boundaries(source):
    if hashlib.sha256(source.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise ValueError("Boundary ZIP differs from the verified 2023-10-23 release.")
    with ZipFile(source, metadata_encoding="cp949") as archive:
        files = {Path(name).suffix: archive.read(name) for name in archive.namelist()}
    source_crs = CRS.from_wkt(files[".prj"].decode("ascii"))
    if source_crs.to_epsg() != 5181:
        raise ValueError("Boundary projection must match the catalog's EPSG:5181.")
    to_wgs84 = Transformer.from_crs(source_crs, "EPSG:4326", always_xy=True).transform
    features = {}
    with shapefile.Reader(shp=BytesIO(files[".shp"]), shx=BytesIO(files[".shx"]),
                          dbf=BytesIO(files[".dbf"]), encoding=files[".cpg"].decode("ascii")) as reader:
        for item in reader.iterShapeRecords():
            record = item.record.as_dict()
            code = record["TRDAR_CD"]
            if code not in EXPECTED:
                continue
            name, district, dong, reported_area = EXPECTED[code]
            attributes = (record["TRDAR_CD_N"], record["SIGNGU_CD_"], record["ADSTRD_CD_"], record["RELM_AR"])
            if code in features or record["TRDAR_SE_C"] != "A" or attributes != EXPECTED[code]:
                raise ValueError(f"Unexpected attributes or duplicate boundary: {code}")
            polygon = shape(item.shape.__geo_interface__)
            label = Point(record["XCNTS_VALU"], record["YDNTS_VALU"])
            if (polygon.geom_type != "Polygon" or not polygon.is_valid or not polygon.covers(label)
                    or abs(polygon.area - reported_area) >= 1.0):
                raise ValueError(f"Invalid polygon, label point, or area: {code}")
            wgs84 = orient(transform(to_wgs84, polygon))
            west, south, east, north = wgs84.bounds
            if not (wgs84.is_valid and 126 < west < east < 128 and 37 < south < north < 38):
                raise ValueError(f"Unexpected longitude/latitude: {code}")
            features[code] = {"type": "Feature", "id": code,
                              "properties": {"areaCode": code, "name": name, "district": district,
                                             "neighborhood": dong, "areaM2": reported_area,
                                             "label": list(to_wgs84(label.x, label.y))},
                              "geometry": mapping(wgs84)}
    if features.keys() != EXPECTED.keys():
        raise ValueError("Boundary release does not contain both areas.")
    if shape(features["3110002"]["geometry"]).intersects(shape(features["3110003"]["geometry"])):
        raise ValueError("The two candidate boundary polygons unexpectedly intersect.")
    return {"type": "FeatureCollection", "source": {"name": "서울 열린데이터광장 상권분석서비스(영역-상권)",
                                                     "url": METADATA_URL, "fileUpdatedOn": "2023-10-23",
                                                     "sourceCrs": "EPSG:5181", "sha256": SOURCE_SHA256},
            "features": list(features.values())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    boundaries = read_boundaries(args.zip)
    args.output.write_text(json.dumps(boundaries, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    for feature in boundaries["features"]:
        polygon = shape(feature["geometry"])
        print(feature["id"], f"{len(polygon.exterior.coords)} vertices", polygon.bounds)


if __name__ == "__main__":
    main()
