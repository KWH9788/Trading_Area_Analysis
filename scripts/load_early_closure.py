"""Write a PostgreSQL load transaction for the fixed early-closure analysis inputs."""

import json
from pathlib import Path
import sys

import pandas as pd

from analysis.src.coffee_early_closure import (
    district_reference, load_file, load_manifest, read_permits,
)
from analysis.src.demand_validation_readiness import SALES, STORES, read_statistics


SCHEMA = "early_closure_v1"
INDUSTRY = "CS100010"

DDL = """
BEGIN;
SET LOCAL lock_timeout = '5s';
CREATE SCHEMA early_closure_v1;

CREATE TABLE early_closure_v1.source_file (
    filename text PRIMARY KEY,
    catalog_url text NOT NULL,
    download_url text NOT NULL,
    catalog_modified date NOT NULL,
    downloaded_on_kst date NOT NULL,
    sha256 text NOT NULL,
    observation_cutoff date,
    loaded_rows integer NOT NULL CHECK (loaded_rows > 0),
    permit_diagnostics jsonb
);
CREATE TABLE early_closure_v1.permit (
    source_file text NOT NULL REFERENCES early_closure_v1.source_file,
    source_year smallint NOT NULL,
    record_no integer NOT NULL,
    opened date,
    closed date,
    district_id text,
    district text,
    dong text,
    stable_location boolean NOT NULL,
    status text NOT NULL,
    PRIMARY KEY (source_year, record_no)
);
CREATE TABLE early_closure_v1.district (
    source_file text NOT NULL REFERENCES early_closure_v1.source_file,
    district_code text PRIMARY KEY,
    district text NOT NULL
);
CREATE TABLE early_closure_v1.sales (
    source_file text NOT NULL REFERENCES early_closure_v1.source_file,
    quarter text NOT NULL,
    area text NOT NULL,
    industry text NOT NULL,
    sales_name text NOT NULL,
    transactions bigint,
    sales_won bigint,
    PRIMARY KEY (quarter, area, industry)
);
CREATE TABLE early_closure_v1.stores (
    source_file text NOT NULL REFERENCES early_closure_v1.source_file,
    quarter text NOT NULL,
    area text NOT NULL,
    industry text NOT NULL,
    store_name text NOT NULL,
    stores bigint,
    openings bigint,
    closures bigint,
    opening_pct bigint,
    closure_pct bigint,
    PRIMARY KEY (quarter, area, industry)
);
"""


def load_inputs(root):
    spec = load_manifest(root)
    datasets = []
    catalog = []

    for filename, entry in spec["files"].items():
        path = load_file(root, spec, filename)
        cutoff = None
        diagnostics = None
        if filename == "districts.zip":
            table = "district"
            rows = district_reference(path).rename_axis("district_code").reset_index()
        else:
            kind, year_text = Path(filename).stem.split("-")
            year = int(year_text)
            if kind == "food":
                table = "permit"
                permits, counts = read_permits(root, spec, year)
                rows = permits[["opened", "closed", "district_id", "district", "dong",
                                "stable_location", "status"]].copy()
                rows.insert(0, "record_no", range(1, len(rows) + 1))
                rows.insert(0, "source_year", year)
                cutoff = spec["observation_cutoffs"][year_text]
                diagnostics = json.dumps({name: int(count) for name, count in counts.items()})
            else:
                table = kind
                fields = {"sales": SALES, "stores": STORES}[kind]
                quarters = tuple(f"{year}{quarter}" for quarter in range(1, 5))
                rows = read_statistics(path, spec["encoding"], quarters, INDUSTRY, fields).reset_index()
                rows.insert(2, "industry", INDUSTRY)
        rows.insert(0, "source_file", filename)
        datasets.append((table, rows))
        catalog.append((filename, entry["catalog"], entry["url"], entry["catalog_modified"],
                        spec["downloaded_on_kst"], entry["sha256"], cutoff, len(rows), diagnostics))

    source_files = pd.DataFrame(catalog, columns=[
        "filename", "catalog_url", "download_url", "catalog_modified", "downloaded_on_kst",
        "sha256", "observation_cutoff", "loaded_rows", "permit_diagnostics",
    ])
    return [("source_file", source_files), *datasets]


def write_transaction(output, datasets):
    output.write(DDL)
    for table, rows in datasets:
        columns = ", ".join(rows.columns)
        output.write(f"COPY {SCHEMA}.{table} ({columns}) FROM STDIN WITH (FORMAT CSV);\n")
        rows.to_csv(output, index=False, header=False, lineterminator="\n", date_format="%Y-%m-%d")
        output.write("\\.\n")

    output.write("""
DO $$ BEGIN
    IF EXISTS (
        SELECT 1 FROM early_closure_v1.source_file AS files
        FULL JOIN (
            SELECT source_file, count(*) AS rows FROM early_closure_v1.permit GROUP BY 1
            UNION ALL
            SELECT source_file, count(*) FROM early_closure_v1.district GROUP BY 1
            UNION ALL
            SELECT source_file, count(*) FROM early_closure_v1.sales GROUP BY 1
            UNION ALL
            SELECT source_file, count(*) FROM early_closure_v1.stores GROUP BY 1
        ) AS loaded ON files.filename = loaded.source_file
        WHERE files.loaded_rows IS DISTINCT FROM loaded.rows
    ) THEN RAISE EXCEPTION 'Loaded row counts differ from source-file catalog'; END IF;
END $$;
GRANT USAGE ON SCHEMA early_closure_v1 TO dashboard;
GRANT SELECT ON ALL TABLES IN SCHEMA early_closure_v1 TO dashboard;
COMMIT;
""")


if __name__ == "__main__":
    datasets = load_inputs(Path.cwd())
    sys.stdout.reconfigure(encoding="utf-8")
    write_transaction(sys.stdout, datasets)
