"""Compare demand proxies from the same quarterly sales files as the outcome."""

from hashlib import file_digest
import json

import pandas as pd


KEY = ['area', 'quarter']
INDUSTRIES = {'coffee': 'CS100010', 'meal': 'CS100001', 'retail': 'CS300002'}
FACTORS = {
    'meal_count': ('한식음식점 전체 거래', '건'),
    'meal_lunch_share': ('한식음식점 11~14시 거래 비중', '%'),
    'retail_count': ('편의점 전체 거래', '건'),
    'retail_weekend_share': ('편의점 주말 거래 비중', '%'),
}
RESULTS = (20243, 20244, 20253, 20254)
BASELINE = 'earlier_coffee_won'
FIELD_NAMES = {
    '기준_년분기_코드': 'quarter',
    '상권_구분_코드': 'area_type',
    '상권_코드': 'area',
    '상권_코드_명': 'name',
    '서비스_업종_코드': 'industry',
    '당월_매출_금액': 'won',
    '당월_매출_건수': 'count',
    '시간대_건수~14_매출_건수': 'lunch',
    '주말_매출_건수': 'weekend',
}


def read_sector_sales(root):
    manifest = json.loads((root / 'evals/coffee-history-v1.json').read_text(encoding='utf-8'))
    raw = root / 'data/raw/seoul-quarter-files'
    result = []
    counts = []
    for entry in manifest['archives']:
        year = entry['year']
        if entry['source'] != 'sales' or year not in (2024, 2025):
            continue
        path = raw / entry['file']
        with path.open('rb') as stream:
            if file_digest(stream, 'sha256').hexdigest() != entry['sha256']:
                raise ValueError(f'입력 해시 불일치 · {path.name}')
        data = pd.read_csv(path, encoding=manifest['encoding'], usecols=list(FIELD_NAMES), dtype=str)
        data = data.rename(columns=FIELD_NAMES)
        if set(data.quarter) != {str(year * 10 + q) for q in range(1, 5)}:
            raise ValueError(f'분기 범위 불일치 · {path.name}')
        chosen = data.loc[data.area_type.eq('A') & data.industry.isin(INDUSTRIES.values())].copy()
        chosen['name'] = chosen.name.str.replace(r'\s+', '', regex=True)
        if (not chosen.area.str.fullmatch(r'\d{7}', na=False).all()
                or chosen.name.isna().any() or chosen.name.eq('').any()
                or chosen.duplicated(KEY + ['industry']).any()):
            raise ValueError(f'상권 식별값 결측 또는 중복 · {path.name}')
        chosen['quarter'] = chosen.quarter.astype(int)
        for measure in ['won', 'count', 'lunch', 'weekend']:
            if not chosen[measure].dropna().str.fullmatch('[0-9]+').all():
                raise ValueError(f'유효하지 않은 값 · {path.name} · {measure}')
            chosen[measure] = chosen[measure].astype('Int64')
        result.append(chosen.drop(columns='area_type'))
        counts.append({'year': year, 'source_rows': len(data), 'selected_rows': len(chosen)})
    return pd.concat(result, ignore_index=True), pd.DataFrame(counts)


def observed_measures(source):
    frames = []
    for label, code in INDUSTRIES.items():
        data = source.loc[source.industry.eq(code)].set_index(KEY)
        if label == 'coffee':
            frames.append(data[['name', 'won']].add_prefix('coffee_'))
            continue
        time_slice = 'lunch' if label == 'meal' else 'weekend'
        denominator = data['count'].where(data['count'].gt(0) & data[time_slice].le(data['count']))
        share = 100 * data[time_slice] / denominator
        frames.append(data[['name', 'count']].assign(**{f'{time_slice}_share': share}).add_prefix(f'{label}_'))
    return pd.concat(frames, axis=1)


def comparison_rows(source):
    observed = observed_measures(source)
    frames = []
    for quarter in RESULTS:
        # Arithmetic stays inside a single year. Matching names must span all three quarters.
        current = observed.xs(quarter, level='quarter')
        previous = observed.xs(quarter - 1, level='quarter')
        earlier = observed.xs(quarter - 2, level='quarter')
        comparison = current[['coffee_name', 'coffee_won']].rename(columns={'coffee_won': 'result_won'})
        comparison = comparison.join(
            previous[['coffee_name', 'coffee_won']].add_prefix('prior_')
        ).join(earlier.add_prefix('earlier_'))
        comparison[BASELINE] = comparison[BASELINE].where(comparison.coffee_name.eq(comparison.earlier_coffee_name))
        comparison['change_won'] = comparison.result_won.sub(comparison.prior_coffee_won).where(
            comparison.coffee_name.eq(comparison.prior_coffee_name)
        )
        comparison['change_pct'] = 100 * comparison.change_won / comparison.prior_coffee_won.where(
            comparison.prior_coffee_won.gt(0)
        )
        for factor in FACTORS:
            sector = factor.split('_', 1)[0]
            comparison[factor] = comparison[f'earlier_{factor}'].where(
                comparison.coffee_name.eq(comparison[f'earlier_{sector}_name'])
            )
        frames.append(comparison.assign(quarter=quarter).reset_index())
    return pd.concat(frames, ignore_index=True)


def common_rows(rows, factors=tuple(FACTORS)):
    return rows.dropna(subset=[BASELINE, 'change_won', 'change_pct', *factors])


def compare_associations(sample, factors=tuple(FACTORS)):
    results = []
    for quarter, subset in sample.groupby('quarter'):
        for factor in factors:
            data = subset[[factor, BASELINE, 'change_won', 'change_pct']].astype(float)
            ranks = data.rank().corr()
            factor_baseline = ranks.loc[factor, BASELINE]
            outcome_baseline = ranks.loc['change_won', BASELINE]
            product = max(0, (1 - factor_baseline**2) * (1 - outcome_baseline**2))
            numerator = ranks.loc[factor, 'change_won'] - factor_baseline * outcome_baseline
            adjusted = numerator / product**0.5 if product else None
            results.append({
                'quarter': quarter, 'factor': factor, 'areas': len(subset),
                'pearson_won': data[factor].corr(data.change_won),
                'rank_won': ranks.loc[factor, 'change_won'],
                'rank_pct': ranks.loc[factor, 'change_pct'],
                'rank_with_baseline': factor_baseline, 'partial_rank_won': adjusted,
            })
    return pd.DataFrame(results)
