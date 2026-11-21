"""Export the verified Seoul reference boundaries as a dashboard GeoJSON."""

import argparse
import json
from pathlib import Path

from pyproj import Transformer
from shapely import from_wkb
from shapely.geometry import mapping
from shapely.ops import transform

from load_dong_boundaries import boundary_rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = boundary_rows()
    source_epsg, updated, sha256 = rows[0][4:]
    project = Transformer.from_crs(source_epsg, 4326, always_xy=True).transform
    features = []
    for code, name, wkb, _, _, _, _ in rows:
        geometry = transform(project, from_wkb(bytes.fromhex(wkb[2:])))
        west, south, east, north = geometry.bounds
        if not geometry.is_valid or not (126 < west < east < 128 and 37 < south < north < 38):
            raise ValueError(f"Invalid WGS84 polygon: {code}")
        features.append({"type": "Feature", "id": code, "properties": {"name": name},
                         "geometry": mapping(geometry)})
    collection = {"type": "FeatureCollection", "features": features,
                  "source": {"catalogUpdated": updated, "sha256": sha256, "sourceEpsg": source_epsg}}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(collection, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{len(features)} reference boundaries ({updated})")


if __name__ == "__main__":
    main()
