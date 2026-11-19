"""Read the frozen D4 raw files without contacting Seoul Open Data or PostgreSQL."""

import hashlib
import json
from pathlib import Path

import pandas as pd

from evals.check_quarter_raw import METRICS, QUARTERS, SOURCES, inspect

ROOT = Path(__file__).resolve().parents[2]
VERSION = "d4-input-v1"
MANIFEST = ROOT / "evals" / f"{VERSION}.json"
AREAS = ("3110002", "3110003")
INDUSTRY = "CS100010"


class InputError(ValueError):
    """An unavailable or mismatched analysis input."""


def _manifest(version):
    if version != VERSION:
        raise InputError(f"지원하는 입력 버전은 {VERSION}입니다.")
    manifest = _read_json(MANIFEST)
    if not isinstance(manifest, dict) or manifest.get("version") != version:
        raise InputError(f"입력 버전이 다릅니다. 저장소의 {VERSION}.json을 확인하세요.")
    return manifest


def _read_json(path, expected_hash=None):
    try:
        data = path.read_bytes()
    except OSError:
        raise InputError(f"{path}을 읽을 수 없습니다. 파일 위치와 읽기 권한을 확인하세요.") from None
    if expected_hash is not None and hashlib.sha256(data).hexdigest() != expected_hash:
        raise InputError(f"{path}의 해시가 다릅니다. D4에서 보관한 원본을 복원하세요.")
    try:
        return json.loads(data)
    except ValueError:
        raise InputError(f"{path}이 올바른 JSON이 아닙니다. 보관 파일을 복원하세요.") from None


def load_quarterly(*, version=VERSION, quarter=None, industry_code=None, area_code=None,
                   raw_root=ROOT / "data" / "raw"):
    """Return separate sales and store rows in a single long-form DataFrame."""
    spec = _manifest(version)["quarterly"]
    directory = Path(raw_root) / "seoul-quarter-probes" / spec["run"]
    selected = {}

    def select(source, period, row):
        area, industry = row["TRDAR_CD"], row["SVC_INDUTY_CD"]
        if area in AREAS and industry == INDUSTRY:
            key = source, period, area, industry
            if key in selected:
                raise InputError("분기 표본에 중복 키가 있습니다. D4 원본을 복원하세요.")
            selected[key] = {metric: row.get(metric) for metric in METRICS[source]}

    try:
        result = inspect(directory, select)
    except InputError:
        raise
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        raise InputError(f"{directory}을 검사할 수 없습니다. D4 실행 폴더와 읽기 권한을 확인하세요.") from None
    expected = {(s, q, a, INDUSTRY) for s in SOURCES for q in QUARTERS for a in AREAS}
    if (not result["passed"] or result["manifest_sha256"] != spec["manifest_sha256"]
            or [g["pages_sha256"] for g in result["groups"]] != spec["pages_sha256"]
            or list(QUARTERS) != spec["quarters"] or len(selected) != spec["stored_rows"]
            or selected.keys() != expected):
        raise InputError("분기 표본이 D4 입력과 다릅니다. D4에서 보관한 원본을 복원하세요.")

    keys = ("source", "quarter", "area_code", "industry_code")
    rows = [dict(zip(keys, key), **selected[key]) for key in sorted(selected)]
    columns = {key: pd.array([row[key] for row in rows], dtype="string") for key in keys}
    for metric in (metric for names in METRICS.values() for metric in names):
        columns[metric] = pd.array([int(row[metric]) if metric in row else pd.NA for row in rows], dtype="Int64")
    frame = pd.DataFrame(columns)
    for column, value in (("quarter", quarter), ("industry_code", industry_code), ("area_code", area_code)):
        if value is not None:
            frame = frame.loc[frame[column] == value]
    return _result(frame, version, spec["stored_rows"])


def load_population(*, version=VERSION, area_code=None, start=None, end=None,
                    raw_root=ROOT / "data" / "raw"):
    """Return fixed population observations. Filter by UTC-normalized [start, end)."""
    specs = _manifest(version)["population"]
    rows = []
    for spec in specs:
        directory = Path(raw_root) / spec["folder"] / spec["run"]
        run = _read_json(directory / "run.json", spec["manifest_sha256"])
        raw = _read_json(directory / "population.json", spec["raw_sha256"])
        row, = raw["CITYDATA"]["LIVE_PPLTN_STTS"]
        observed = pd.Timestamp(row["PPLTN_TIME"], tz="Asia/Seoul")
        if row["AREA_CD"] != spec["area_code"] or observed != pd.Timestamp(spec["observed_at"]):
            raise InputError("인구 관측 키가 D4 입력과 다릅니다. D4 원본을 복원하세요.")
        archived = run["mode"] == "authenticated_http"
        rows.append({
            "area_code": row["AREA_CD"],
            "observed_at": observed,
            "collected_at": run["started_utc" if archived else "collected_utc"],
            "collected_time_basis": "run_start_approx" if archived else "response_received",
            "source_run": spec["run"],
            "population_min": int(row["AREA_PPLTN_MIN"]),
            "population_max": int(row["AREA_PPLTN_MAX"]),
        })
    frame = pd.DataFrame(rows).astype({
        "area_code": "string", "collected_time_basis": "string", "source_run": "string",
        "population_min": "Int64", "population_max": "Int64",
    })
    for column in ("observed_at", "collected_at"):
        frame[column] = pd.to_datetime(frame[column], utc=True, format="mixed")
    frame = frame.sort_values(["area_code", "observed_at"])
    if area_code is not None:
        frame = frame.loc[frame["area_code"] == area_code]
    lower, upper = _timestamp(start), _timestamp(end)
    if lower is not None and upper is not None and lower >= upper:
        raise InputError("인구 기간은 시작 시각이 종료 시각보다 빨라야 합니다.")
    if lower is not None:
        frame = frame.loc[frame["observed_at"] >= lower]
    if upper is not None:
        frame = frame.loc[frame["observed_at"] < upper]
    return _result(frame, version, len(specs))


def _timestamp(value):
    if value is None:
        return None
    try:
        timestamp = pd.Timestamp(value)
    except (ValueError, TypeError):
        raise InputError("인구 기간은 2026-11-17T21:20:00+09:00 같은 시각으로 입력하세요.") from None
    if pd.isna(timestamp) or timestamp.tzinfo is None:
        raise InputError("인구 기간에는 시간대를 넣으세요. 예: 2026-11-17T21:20:00+09:00")
    return timestamp


def _result(frame, version, input_rows):
    frame = frame.reset_index(drop=True)
    frame.attrs.update(input_version=version, input_rows=input_rows)
    return frame
