"""Load the team server's archived 2025 CSVs into two population tables."""

from collections import defaultdict
import csv
import hashlib
import io
from pathlib import Path
import subprocess
from zipfile import ZipFile


ARCHIVES = Path('data/raw/living-dong-2025')
DOMESTIC = 'seoul_2025.living_population_domestic'
FOREIGN = 'seoul_2025.living_population_foreign'
TABLE_BY_KIND = {'domestic': DOMESTIC, 'long_stay': FOREIGN, 'short_stay': FOREIGN}
CATALOG = 'seoul_2025.living_file'
PSQL = [
    'docker', 'compose', '--project-directory', 'infra/server', 'exec', '-T',
    'db', 'psql', '-X', '-q', '-v', 'ON_ERROR_STOP=1', '-U', 'postgres', '-d', 'trading',
]
COMMON_COLUMNS = ['기준일ID', '시간대구분', '행정동코드', '총생활인구수']
COLUMN_COUNTS = {'domestic': 32, 'long_stay': 6, 'short_stay': 6}


def identifier(name):
    return '"' + name.replace('"', '""') + '"'


def read_catalog():
    query = f'''COPY (
        SELECT kind, month, filename, sha256 FROM {CATALOG} ORDER BY kind, month
    ) TO STDOUT WITH CSV HEADER'''
    result = subprocess.run(PSQL + ['-c', query], check=True, capture_output=True, text=True)
    records = list(csv.DictReader(io.StringIO(result.stdout)))
    expected = {(kind, f'2025{month:02d}') for kind in COLUMN_COUNTS for month in range(1, 13)}
    if len(records) != len(expected) or {(row['kind'], row['month']) for row in records} != expected:
        raise ValueError('Expected one archived file for each 2025 month and population type')
    for row in records:
        name = row['filename']
        if Path(name).name != name or not name.endswith(f"{row['month']}.zip"):
            raise ValueError(f'Unexpected archive filename: {name}')
    return records


def csv_member(archive):
    candidates = [entry for entry in archive.namelist()
                  if entry.lower().endswith('.csv') and not entry.startswith('__MACOSX/')]
    if len(candidates) != 1:
        raise ValueError(f'Expected exactly one CSV in {archive.filename}')
    return candidates[0]


def read_header(raw):
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = raw.decode('cp949').removeprefix('?')
    return next(csv.reader([text]))


def archive_columns(records):
    headers = defaultdict(list)
    for record in records:
        path = ARCHIVES / record['filename']
        kind = record['kind']
        with ZipFile(path) as archive, archive.open(csv_member(archive)) as file:
            columns = read_header(file.readline())
        if (columns[:4] != COMMON_COLUMNS or len(columns) != COLUMN_COUNTS[kind]
                or len(set(columns)) != len(columns)
                or any(not 0 < len(name.encode('utf-8')) <= 63 for name in columns)
                or (headers[kind] and columns != headers[kind])):
            raise ValueError(f'Unexpected CSV header: {path}')
        headers[kind] = columns
    return headers


def write_rows(source, destination, width, path):
    writer = csv.writer(destination, lineterminator='\n')
    for line_number, row in enumerate(csv.reader(source, strict=True), start=2):
        if len(row) < width or any(row[width:]):
            raise ValueError(f'Unexpected CSV field count: {path}, row {line_number}')
        writer.writerow(row[:width])


def load(records, headers):
    if headers['long_stay'] != headers['short_stay']:
        raise ValueError('Expected both foreign population types to use the same source columns')
    with subprocess.Popen(PSQL, stdin=subprocess.PIPE) as process, io.TextIOWrapper(
        process.stdin, encoding='utf-8', newline=''
    ) as sql:
        write = sql.write
        write(f'''BEGIN;
        SET LOCAL lock_timeout = '5s';
        LOCK TABLE {CATALOG} IN SHARE MODE;
        ''')
        for table, columns, kinds in (
            (DOMESTIC, headers['domestic'], "'domestic'"),
            (FOREIGN, headers['long_stay'], "'long_stay', 'short_stay'"),
        ):
            definitions = ',\n'.join(f'{identifier(name)} text' for name in columns)
            write(f'''CREATE TABLE {table} (
            kind text NOT NULL CHECK (kind IN ({kinds})),
            {definitions},
            day date GENERATED ALWAYS AS (
                make_date(left("기준일ID", 4)::int, substr("기준일ID", 5, 2)::int, right("기준일ID", 2)::int)
            ) STORED NOT NULL CHECK (day BETWEEN DATE '2025-01-01' AND DATE '2025-12-31'),
            hour smallint GENERATED ALWAYS AS ("시간대구분"::smallint) STORED NOT NULL CHECK (hour BETWEEN 0 AND 23),
            dong text GENERATED ALWAYS AS ("행정동코드") STORED NOT NULL CHECK (dong ~ '^[0-9]{{8}}$'),
            population numeric GENERATED ALWAYS AS (nullif(nullif("총생활인구수", ''), '*')::numeric) STORED
                CHECK (population >= 0),
            missing_reason text GENERATED ALWAYS AS (
                CASE "총생활인구수" WHEN '' THEN 'empty' WHEN '*' THEN 'suppressed' END
            ) STORED,
            CHECK ("기준일ID" ~ '^[0-9]{{8}}$'),
            CHECK ("총생활인구수" IS NOT NULL)
        );
            ''')
        for record in records:
            kind = record['kind']
            table = TABLE_BY_KIND[kind]
            path = ARCHIVES / record['filename']
            column_list = ', '.join(map(identifier, headers[kind]))
            write(f"ALTER TABLE {table} ALTER COLUMN kind SET DEFAULT '{kind}';\n")
            write(f'COPY {table} ({column_list}) FROM STDIN WITH (FORMAT CSV, FORCE_NOT_NULL ({column_list}));\n')
            with path.open('rb') as source:
                if hashlib.file_digest(source, 'sha256').hexdigest() != record['sha256']:
                    raise ValueError(f'SHA-256 mismatch: {path}')
                with ZipFile(source) as archive, archive.open(csv_member(archive)) as file:
                    if read_header(file.readline()) != headers[kind]:
                        raise ValueError(f'CSV header changed: {path}')
                    with io.TextIOWrapper(file, encoding='utf-8', newline='') as rows:
                        write_rows(rows, sql, len(headers[kind]), path)
            write('\\.\n')
            print(f'Sent {path.name}', flush=True)

        for table in (DOMESTIC, FOREIGN):
            write(f'''ALTER TABLE {table} ALTER COLUMN kind DROP DEFAULT;
            ALTER TABLE {table} ADD PRIMARY KEY (kind, day, hour, dong);
            ANALYZE {table};
            ''')
        write(f'''DO $$ BEGIN
            IF EXISTS (
                SELECT 1 FROM {CATALOG} AS files
                FULL JOIN (
                    SELECT kind, to_char(day, 'YYYYMM') AS month, count(*) AS rows FROM {DOMESTIC} GROUP BY 1, 2
                    UNION ALL
                    SELECT kind, to_char(day, 'YYYYMM') AS month, count(*) AS rows FROM {FOREIGN} GROUP BY 1, 2
                ) AS loaded USING (kind, month)
                WHERE files.row_count IS DISTINCT FROM loaded.rows
            ) THEN RAISE EXCEPTION 'Loaded row counts differ from archive catalog'; END IF;
        END $$;
        GRANT USAGE ON SCHEMA seoul_2025 TO dashboard;
        GRANT SELECT ON {DOMESTIC}, {FOREIGN} TO dashboard;
        COMMIT;
        ''')
    if process.returncode:
        raise subprocess.CalledProcessError(process.returncode, PSQL)


def main():
    records = read_catalog()
    load(records, archive_columns(records))
    print(f'Loaded {len(records)} verified archives into {DOMESTIC} and {FOREIGN}')


if __name__ == '__main__':
    main()
