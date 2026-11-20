"""Compare lagged indicators on the same Seoul coffee-area observations."""

import pandas as pd


RESULT_QUARTERS = (20243, 20244, 20253, 20254)
FACTORS = {
    'transactions_change': ('거래 건수 변화', '건'),
    'stores_change': ('전체 점포 수 변화', '개'),
    'franchise_share_change': ('프랜차이즈 비중 변화', '%p'),
}
POPULATION = {
    'weekday_lunch': '평일 점심',
    'weekend_daytime': '주말 낮',
}


def quarterly_changes(history):
    """Keep gaps in each year's calendar and use only adjacent observations."""
    history = history.assign(quarter=history.quarter.astype(int))
    frames = []
    for year in (2024, 2025):
        source = history.loc[history.quarter // 10 == year]
        calendar = pd.MultiIndex.from_product(
            [sorted(source.area.unique()), range(year * 10 + 1, year * 10 + 5)],
            names=['area', 'quarter'],
        )
        frame = source.set_index(['area', 'quarter']).reindex(calendar)
        frame['franchise_share'] = 100 * frame.franchise / frame.stores.where(frame.stores.gt(0))
        by_area = frame.groupby(level='area')
        same_sales_name = frame.sales_name.eq(by_area.sales_name.shift())
        same_store_name = frame.store_name.eq(by_area.store_name.shift())
        frame['sales_change'] = by_area.sales_won.diff().where(same_sales_name)
        frame['prior_sales'] = by_area.sales_won.shift()
        frame['prior_sales_change'] = by_area.sales_change.shift()
        frame['transactions_change'] = by_area.transactions.diff().where(same_sales_name)
        frame['stores_change'] = by_area.stores.diff().where(same_store_name)
        frame['franchise_share_change'] = by_area.franchise_share.diff().where(same_store_name)
        frame[list(FACTORS)] = by_area[list(FACTORS)].shift()
        frame['prior_names_match'] = by_area.name_match.shift().eq(True) & by_area.name_match.shift(2).eq(True)
        frames.append(frame.reset_index())
    return pd.concat(frames, ignore_index=True)


def common_sample(panel):
    results = panel.loc[panel.quarter.isin(RESULT_QUARTERS)]
    return results.loc[results.prior_names_match].dropna(
        subset=['sales_change', 'prior_sales_change', *FACTORS]
    )


def associations(sample):
    """Show direction, standardized size and rank sensitivity on identical rows."""
    rows = []
    for quarter, group in sample.groupby('quarter'):
        for factor in [*FACTORS, 'prior_sales_change']:
            x = group[factor].astype(float)
            y = group.sales_change.astype(float)
            has_variation = x.nunique() > 1 and y.nunique() > 1
            rows.append({
                'quarter': quarter,
                'factor': factor,
                'areas': len(group),
                'pearson': x.corr(y) if has_variation else None,
                'spearman': x.rank().corr(y.rank()) if has_variation else None,
            })
    return pd.DataFrame(rows)


def read_population(path):
    """Load the separate administrative-dong aggregates with day denominators."""
    population = pd.read_csv(path, dtype={'dong': str})
    complete_key = ['quarter', 'dong', 'indicator']
    calendar = pd.DataFrame({'day': pd.date_range('2025-01-01', '2025-12-31')})
    calendar['quarter'] = 20250 + calendar.day.dt.quarter
    calendar['indicator'] = calendar.day.dt.dayofweek.ge(5).map(
        {False: 'weekday_lunch', True: 'weekend_daytime'}
    )
    expected = calendar.groupby(['quarter', 'indicator']).size()
    population = population.join(expected.rename('calendar_days'), on=['quarter', 'indicator'])
    if (population[complete_key].isna().any().any()
            or population.duplicated(complete_key).any()
            or len(population) != population.dong.nunique() * len(expected)
            or not population.expected_days.eq(population.calendar_days).all()
            or not population.observed_days.between(0, population.expected_days).all()
            or not population.mean_people.notna().eq(population.observed_days.gt(0)).all()
            or not population.mean_people.dropna().ge(0).all()
            or population.file_list_md5.nunique(dropna=False) != 1
            or not population.file_list_md5.str.fullmatch('[0-9a-f]{32}', na=False).all()):
        raise ValueError('행정동 생활인구 집계의 키, 날짜 분모 또는 원본 식별자를 확인하세요.')
    population = population.sort_values(complete_key)
    population['change_people'] = population.groupby(['dong', 'indicator']).mean_people.diff()
    return population.drop(columns='calendar_days')


def configure_plots():
    from matplotlib import font_manager, rcParams

    fonts = {font.name for font in font_manager.fontManager.ttflist}
    for name in ('AppleGothic', 'Malgun Gothic', 'Noto Sans CJK KR', 'NanumGothic'):
        if name in fonts:
            rcParams.update({'font.family': name, 'axes.unicode_minus': False})
            return
    raise RuntimeError('한글 글꼴이 필요합니다 (Noto Sans CJK KR 등).')
