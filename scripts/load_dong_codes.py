"""Write a PostgreSQL transaction for Seoul's official monthly dong code CSVs."""

import csv
import hashlib
from io import TextIOWrapper
from pathlib import Path
import re
import sys
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "data/raw/dong-code-reference/SEOUL_ADMI_202301_202610.zip"
SHA256 = "47731ef674cdf055f54b90e6cffd626cc6a2aac4a5b3bcdbc543f1a28ebf13cd"
HEADER = ["SIDO_NM", "SGG_NM", "ADMI_NM", "ADMI_CD", "FULL_NM", "BASE_YM"]

DDL = """BEGIN;
SET LOCAL lock_timeout = '5s';
CREATE TABLE IF NOT EXISTS dong_raw.dong_codes (
    base_month text NOT NULL CHECK (base_month ~ '^[0-9]{4}(0[1-9]|1[0-2])$'),
    dong_code text NOT NULL CHECK (dong_code ~ '^[0-9]{8}$'),
    city_name text NOT NULL,
    district_name text NOT NULL,
    dong_name text NOT NULL,
    full_name text NOT NULL,
    source_sha256 text NOT NULL CHECK (source_sha256 ~ '^[0-9a-f]{64}$'),
    PRIMARY KEY (base_month, dong_code)
);
CREATE TEMP TABLE incoming_dong_codes (LIKE dong_raw.dong_codes INCLUDING ALL) ON COMMIT DROP;
COPY incoming_dong_codes FROM STDIN WITH (FORMAT CSV);
"""

FINISH = r"""\.
LOCK TABLE dong_raw.dong_codes IN SHARE ROW EXCLUSIVE MODE;
INSERT INTO dong_raw.dong_codes
SELECT * FROM incoming_dong_codes
ON CONFLICT (base_month, dong_code) DO NOTHING;
DO $$
BEGIN
    IF EXISTS (
        SELECT * FROM incoming_dong_codes
        EXCEPT
        SELECT * FROM dong_raw.dong_codes
    ) THEN
        RAISE EXCEPTION 'Existing monthly dong code rows differ from the selected archive';
    END IF;
END
$$;
GRANT SELECT ON dong_raw.dong_codes TO dashboard;
COMMIT;
"""


def code_rows():
    expected_months = [
        f"{year}{month:02d}"
        for year in range(2023, 2027)
        for month in range(1, 13)
        if (year, month) <= (2026, 10)
    ]
    members = [f"SEOUL_ADMI/ADMI_{month}.csv" for month in expected_months]
    rows = []
    with ARCHIVE.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256:
            raise ValueError(f"SHA-256 mismatch: {ARCHIVE}")
        with ZipFile(stream) as archive:
            if sorted(name for name in archive.namelist() if name.endswith(".csv")) != members:
                raise ValueError("Unexpected months in the code archive")
            for month, member in zip(expected_months, members, strict=True):
                with TextIOWrapper(archive.open(member), encoding="utf-8-sig", newline="") as data:
                    reader = csv.reader(data, strict=True)
                    if next(reader) != HEADER:
                        raise ValueError(f"Unexpected columns: {member}")
                    codes = set()
                    for city, district, dong, code, full_name, base_month in reader:
                        if city != "서울특별시":
                            continue
                        if (base_month != month or not re.fullmatch(r"11[0-9]{6}", code)
                                or code in codes or not all((district, dong, full_name))):
                            raise ValueError(f"Invalid or duplicate Seoul code: {member} {code}")
                        codes.add(code)
                        rows.append((month, code, city, district, dong, full_name, SHA256))
                    if not codes:
                        raise ValueError(f"No Seoul codes: {member}")
    return rows


if __name__ == "__main__":
    rows = code_rows()
    sys.stdout.write(DDL)
    csv.writer(sys.stdout, lineterminator="\n").writerows(rows)
    sys.stdout.write(FINISH)
