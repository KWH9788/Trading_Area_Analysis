"""Audit published demand and access inputs before any sales-value comparisons."""

import json

import pandas as pd

from coffee_boundary_audit import checked_file, read_list
from coffee_history import read_history


KEY = ['quarter', 'area']
IDENTIFIERS = {
    '기준_년분기_코드': 'quarter',
    '상권_구분_코드': 'area_type',
    '상권_코드': 'area',
    '상권_코드_명': 'name',
}
FOOTFALL = {
    'footfall_total': '총_유동인구_수',
    'lunch': '시간대_11_14_유동인구_수',
    'saturday': '토요일_유동인구_수',
    'sunday': '일요일_유동인구_수',
}
FACILITIES = {
    'facility_total': '집객시설_수',
    'subway': '지하철_역_수',
    'bus': '버스_정거장_수',
}
LABELS = {
    'footfall_total': '전체 길단위인구',
    'lunch': '11~14시 길단위인구',
    'weekend': '토·일 길단위인구',
    'facility_total': '전체 집객시설',
    'subway': '지하철역',
    'bus': '버스 정거장',
}


def read_source(raw, entry, manifest, measures):
    source = pd.read_csv(checked_file(raw, entry), encoding=manifest['encoding'], dtype=str,
                         keep_default_na=False, na_values=['']).rename(columns=IDENTIFIERS)
    if (len(source) != entry['rows']
            or not source.quarter.str.fullmatch(r'\d{4}[1-4]', na=False).all()
            or not source.area.str.fullmatch(r'\d{7}', na=False).all()
            or source[['area_type', 'name']].isna().any().any()
            or source.name.str.strip().eq('').any()
            or source.duplicated(['quarter', 'area_type', 'area']).any()):
        raise ValueError(f"원본 행 수, 상권 키 또는 이름 확인 필요 · {entry['file']}")
    selected = source.loc[
        source.area_type.eq(manifest['area_type'])
        & source.quarter.between(manifest['first_quarter'], manifest['last_quarter'])
    ].copy()
    selected['name'] = selected.name.str.replace(r'\s+', '', regex=True)
    columns = {label: key for key, label in measures.items()}
    for label in columns:
        if not selected[label].dropna().str.fullmatch(r'[0-9]+').all():
            raise ValueError(f"음수 또는 정수가 아닌 값 · {entry['file']} · {label}")
        selected[label] = selected[label].astype('Int64')
    return selected[KEY + ['name', *columns]].rename(columns=columns)


def audit_rows(root):
    raw = root / 'data/raw'
    manifest = json.loads((root / 'evals/coffee-demand-access-v1.json').read_text(encoding='utf-8'))
    boundary = json.loads((root / 'evals/coffee-boundary-v1.json').read_text(encoding='utf-8'))
    reference = read_list(raw, boundary['lists']['v4'])
    footfall = read_source(raw, manifest['sources']['footfall'], manifest, FOOTFALL)
    facilities = read_source(raw, manifest['sources']['facilities'], manifest, FACILITIES)
    footfall['weekend'] = footfall.saturday + footfall.sunday
    footfall = footfall.rename(columns={'name': 'footfall_name'})
    facilities = facilities.rename(columns={'name': 'facility_name'})

    sales, _ = read_history(root)
    sales = sales.loc[
        sales.quarter.between(manifest['first_quarter'], manifest['last_quarter'])
        & sales.sales_won.notna(),
        KEY + ['sales_name'],
    ]
    # Only the identifiers enter this audit. Sales amounts stay in the sales source.
    first, last = manifest['first_quarter'], manifest['last_quarter']
    periods = pd.period_range(f'{first[:4]}Q{first[-1]}', f'{last[:4]}Q{last[-1]}', freq='Q')
    quarters = periods.strftime('%Y%q')
    areas = set(reference.index) | set(footfall.area) | set(facilities.area) | set(sales.area)
    calendar = pd.MultiIndex.from_product([quarters, sorted(areas)], names=KEY).to_frame(index=False)
    rows = (calendar.merge(footfall, on=KEY, how='left', validate='one_to_one')
            .merge(facilities, on=KEY, how='left', validate='one_to_one')
            .merge(sales, on=KEY, how='left', validate='one_to_one'))
    rows['v4_name'] = rows.area.map(reference.name)
    return rows


def coverage(rows):
    sales = rows.sales_name.notna()
    footfall = rows.footfall_name.notna()
    facility = rows.facility_name.notna()
    footfall_match = sales & rows.sales_name.eq(rows.footfall_name)
    facility_match = sales & rows.sales_name.eq(rows.facility_name)
    named_reference = sales & rows.sales_name.eq(rows.v4_name)
    return rows.assign(
        v4_rows=rows.v4_name.notna(),
        sales_rows=sales,
        footfall_rows=footfall,
        facility_rows=facility,
        sales_footfall_key=sales & footfall,
        sales_footfall_name=footfall_match,
        sales_facility_key=sales & facility,
        sales_facility_name=facility_match,
        all_three_names=footfall_match & facility_match,
        all_three_and_v4=footfall_match & facility_match & named_reference,
    ).groupby('quarter')[[
        'v4_rows', 'sales_rows', 'footfall_rows', 'facility_rows',
        'sales_footfall_key', 'sales_footfall_name', 'sales_facility_key', 'sales_facility_name',
        'all_three_names', 'all_three_and_v4',
    ]].sum()


def indicator_checks(rows, indicator):
    name = 'facility_name' if indicator in FACILITIES else 'footfall_name'
    quarter_number = rows.quarter.str[:4].astype(int) * 4 + rows.quarter.str[-1].astype(int)
    history = rows.assign(quarter_number=quarter_number).sort_values(KEY).groupby('area')
    prior_name = history[name].shift()
    prior_value = history[indicator].shift()
    valid = rows[indicator].notna()
    adjacent = quarter_number.sub(history.quarter_number.shift()).eq(1)
    comparable = valid & prior_value.notna() & rows[name].eq(prior_name) & adjacent
    detail = rows.assign(
        row_present=rows[name].notna(),
        valid=valid,
        zero=rows[indicator].eq(0).fillna(False),
        comparable=comparable,
        changed=comparable & rows[indicator].ne(prior_value).fillna(False),
        change=rows[indicator].sub(prior_value).where(comparable),
    )
    summary = detail.groupby('quarter').agg(
        v4_areas=('v4_name', 'count'), source_rows=('row_present', 'sum'),
        valid_values=('valid', 'sum'), zero_values=('zero', 'sum'),
        pairs=('comparable', 'sum'), changed=('changed', 'sum'),
        median=(indicator, 'median'), median_change=('change', 'median'),
    )
    summary['missing_fields'] = summary.source_rows - summary.valid_values
    return detail, summary
