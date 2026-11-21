"""Read audited early-closure inputs from the team PostgreSQL snapshot over SSH."""

from collections import Counter
import json
import subprocess

import pandas as pd

from analysis.src.coffee_early_closure import combine_prior_statistics
from analysis.src.demand_validation_readiness import SALES, STORES


TEAM_SSH_TARGET = "data@100.120.80.79"
DIAGNOSTIC_COLUMNS = (
    "file_rows", "coffee_rows", "missing_id_rows", "duplicate_extra_rows",
    "ambiguous_dong_permits", "unique_permits",
)
REMOTE_QUERY = (
    "cd ~/.local/share/trading-area-project/infra/server && "
    "docker compose exec -T db sh -c 'PGPASSWORD=\"$READER_PASSWORD\" PGCLIENTENCODING=UTF8 "
    "psql -X -qAt -h 127.0.0.1 -U dashboard -d trading -v ON_ERROR_STOP=1 -f -'"
)
SNAPSHOT_SQL = """\
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '30s';
SELECT json_build_object(
    'files', (SELECT json_agg(f ORDER BY filename) FROM early_closure_v1.source_file AS f),
    'districts', (SELECT json_agg(d ORDER BY district_code) FROM early_closure_v1.district AS d),
    'permits', (SELECT json_agg(p ORDER BY source_year, record_no) FROM early_closure_v1.permit AS p),
    'sales', (SELECT json_agg(s ORDER BY quarter, area) FROM early_closure_v1.sales AS s),
    'stores', (SELECT json_agg(s ORDER BY quarter, area) FROM early_closure_v1.stores AS s)
);
COMMIT;
"""


def read_snapshot():
    command = [
        "ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=7",
        "-o", "StrictHostKeyChecking=yes", TEAM_SSH_TARGET, REMOTE_QUERY,
    ]
    try:
        result = subprocess.run(command, input=SNAPSHOT_SQL.encode("utf-8"),
                                capture_output=True, check=True, timeout=60)
    except FileNotFoundError as exc:
        raise RuntimeError("팀 DB에 연결하려면 OpenSSH 클라이언트가 필요합니다.") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("팀 DB 조회 시간이 초과됐습니다. Tailscale과 SSH 접속을 확인하세요.") from exc
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"팀 DB 조회 실패 (종료 코드 {exc.returncode})\n{detail}") from exc
    return json.loads(result.stdout)


def prepare_snapshot(snapshot, spec, years, indicator_years):
    files = {entry["filename"]: entry for entry in snapshot["files"] or []}
    expected_hashes = {name: entry["sha256"] for name, entry in spec["files"].items()}
    if {name: entry["sha256"] for name, entry in files.items()} != expected_hashes:
        raise ValueError("팀 DB 입력 파일 목록 또는 SHA-256이 early-closure-v1 명세와 다릅니다.")

    counts = Counter(
        row["source_file"] for key in ("districts", "permits", "sales", "stores")
        for row in snapshot[key] or []
    )
    if counts != {name: entry["loaded_rows"] for name, entry in files.items()}:
        raise ValueError("팀 DB 입력의 파일별 행 수가 적재 기록과 다릅니다.")

    districts = pd.Series(
        {row["district_code"]: row["district"] for row in snapshot["districts"]}, name="district"
    )
    permits = pd.DataFrame(snapshot["permits"]).rename(columns={"source_year": "cohort"})
    for column in ("opened", "closed"):
        permits[column] = pd.to_datetime(permits[column], format="%Y-%m-%d")
    permits = permits.astype({"district": "string", "dong": "string", "status": "string"})

    permit_inputs = {}
    for year in years:
        filename = f"food-{year}.csv"
        entry = files[filename]
        if entry["observation_cutoff"] != spec["observation_cutoffs"][str(year)]:
            raise ValueError(f"팀 DB 입력의 관측 종료일이 명세와 다릅니다. {filename}")
        diagnostics = entry["permit_diagnostics"] or {}
        if diagnostics.keys() != set(DIAGNOSTIC_COLUMNS) or diagnostics["unique_permits"] != entry["loaded_rows"]:
            raise ValueError(f"팀 DB 입력의 인허가 진단 건수가 적재 기록과 다릅니다. {filename}")
        # PostgreSQL jsonb returns keys in a different order than the file audit.
        ordered_counts = {key: diagnostics[key] for key in DIAGNOSTIC_COLUMNS}
        permit_inputs[year] = (permits.loc[permits.cohort.eq(year)], ordered_counts)

    statistics = {}
    for name, fields in (("sales", SALES), ("stores", STORES)):
        columns = ["quarter", "area", *fields.values()]
        values = list(fields.values())[1:]
        frame = pd.DataFrame(snapshot[name], dtype=object)
        statistics[name] = (frame.loc[frame.industry.eq("CS100010"), columns]
                            .astype(dict.fromkeys(values, "Int64"))
                            .set_index(["quarter", "area"], verify_integrity=True))

    indicator_inputs = {}
    for year in indicator_years:
        quarter = f"{year - 1}2"
        indicator_inputs[year] = combine_prior_statistics(
            statistics["sales"].loc[[quarter]], statistics["stores"].loc[[quarter]], districts
        )
    return districts, permit_inputs, indicator_inputs


def load_team_inputs(spec, years, indicator_years):
    return prepare_snapshot(read_snapshot(), spec, years, indicator_years)
