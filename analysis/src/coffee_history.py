"""Load the pinned Seoul coffee and beverage quarterly files."""

from hashlib import file_digest
import json

import pandas as pd


def read_history(root, *, extra_archives=(), all_area_types=False):
    manifest = json.loads((root / 'evals/coffee-history-v1.json').read_text(encoding='utf-8'))
    raw = root / 'data/raw/seoul-quarter-files'

    korean_keys = ['기준_년분기_코드', '상권_구분_코드', '상권_코드', '서비스_업종_코드', '상권_코드_명']
    english_keys = ['stdr_yyqu_cd', 'trdar_se_cd', 'trdar_cd', 'svc_induty_cd', 'trdar_cd_nm']
    keys = ['quarter', 'area_type', 'area', 'industry', 'name']
    join_keys = ['quarter', 'area_type', 'area'] if all_area_types else ['quarter', 'area']
    frames = {'sales': [], 'stores': []}
    file_counts = []
    for archive in [*extra_archives, *manifest['archives']]:
        year, source = archive['year'], archive['source']
        path = raw / archive['file']
        with path.open('rb') as stream:
            if file_digest(stream, 'sha256').hexdigest() != archive['sha256']:
                raise ValueError(f'입력 해시 불일치 · {path.name}')
        if source == 'sales':
            columns = dict(zip(korean_keys + ['당월_매출_금액', '당월_매출_건수'],
                               keys + ['sales_won', 'transactions'], strict=True))
        else:
            fields = (english_keys + ['stor_co', 'similr_induty_stor_co', 'frc_stor_co'] if year == 2025
                      else korean_keys + ['점포_수', '유사_업종_점포_수', '프랜차이즈_점포_수'])
            columns = dict(zip(fields, keys + ['ordinary', 'stores', 'franchise'], strict=True))
        data = pd.read_csv(path, encoding=manifest['encoding'], usecols=list(columns), dtype=str).rename(columns=columns)
        quarters = [f'{year}{quarter}' for quarter in range(1, 5)]
        if set(data.quarter) != set(quarters):
            raise ValueError(f'분기 범위 불일치 · {path.name}')
        selected = data.industry.eq(manifest['industry'])
        if not all_area_types:
            selected &= data.area_type.eq(manifest['area_type'])
        filtered = data.loc[selected].copy()
        if filtered[[*join_keys, 'name']].isna().any().any() or filtered.duplicated(join_keys).any():
            raise ValueError(f'상권 식별값 결측 또는 중복 · {path.name}')
        measures = list(columns.values())[len(keys):]
        for column in measures:
            values = filtered[column]
            if not values.dropna().str.fullmatch('[0-9]+').all():
                raise ValueError(f'유효하지 않은 값 · {path.name} {column}')
            filtered[column] = values.astype('Int64')
        if source == 'stores':
            valid = filtered.dropna(subset=measures)
            if not valid.stores.eq(valid.ordinary + valid.franchise).all():
                raise ValueError(f'점포 합계 불일치 · {path.name}')
        file_counts.append((year, source, len(data), len(filtered)))
        frames[source].append(filtered[[*join_keys, 'name', *measures]])

    sales = pd.concat(frames['sales'], ignore_index=True).rename(columns={'name': 'sales_name'})
    stores = pd.concat(frames['stores'], ignore_index=True).rename(columns={'name': 'store_name'})
    panel = sales.merge(stores, on=join_keys, how='outer', validate='one_to_one')
    for column in ['sales_name', 'store_name']:
        panel[column] = panel[column].str.replace(r'\s+', '', regex=True)
    panel['name_match'] = panel.sales_name.notna() & panel.sales_name.eq(panel.store_name)
    panel['joint'] = panel.name_match & panel[['sales_won', 'stores', 'franchise']].notna().all(axis=1)
    counts = pd.DataFrame(file_counts, columns=['year', 'source', 'file_rows', 'selected_rows'])
    return panel, counts
