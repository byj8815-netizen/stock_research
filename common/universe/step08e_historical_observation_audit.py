#!/usr/bin/env python3
"""Step 8-E: read-only historical observation audit; does NOT verify delisting."""
from pathlib import Path
import argparse
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path.home()
DEFAULT_TRIAGE = ROOT / 'stock_analysis/step08_historical_triage/step08d_all_212_triage.csv'
DEFAULT_INVENTORY = ROOT / 'stock_inventory_v2.csv'
DEFAULT_OUT = ROOT / 'stock_analysis/step08_historical_observation'
GROUPS = ['company_like_needs_historical_check', 'ambiguous_needs_manual_check']

def read_csv(path):
    if not path.is_file():
        raise FileNotFoundError(f'파일이 없습니다: {path}')
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding='utf-8-sig')

def choose(df, names):
    for n in names:
        if n in df.columns:
            return n
    return None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--triage', type=Path, default=DEFAULT_TRIAGE)
    ap.add_argument('--inventory', type=Path, default=DEFAULT_INVENTORY)
    ap.add_argument('--out', type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()
    a = read_csv(args.triage)
    inv = read_csv(args.inventory)
    if not {'ticker_code','review_group'}.issubset(a.columns):
        raise ValueError(f'8-D 필수 컬럼 없음: {a.columns.tolist()}')
    key = choose(inv, ['ticker_code','code','ticker','stock_code','종목코드'])
    if key is None:
        raise ValueError(f'인벤토리 종목코드 컬럼을 찾지 못함: {inv.columns.tolist()}')
    a['ticker_code'] = a['ticker_code'].str.strip().str.upper().str.zfill(6)
    inv['ticker_code'] = inv[key].str.strip().str.upper().str.zfill(6)
    if a['ticker_code'].duplicated().any() or inv['ticker_code'].duplicated().any():
        raise ValueError('종목코드 중복 발견. 자동 병합을 중단합니다.')
    targets = a[a['review_group'].isin(GROUPS)].copy()
    fields = {
        'first_observed': ['first_observed','first_date','first_seen','first_observed_date'],
        'last_observed': ['last_observed','last_date','last_seen','last_observed_date'],
        'observed_dates': ['observed_dates','observed_date_count','n_dates','date_count','observed_days'],
        'internal_missing_candidates': ['internal_missing_candidates','internal_gap_candidates','internal_gaps'],
    }
    rename = {}
    for canonical, aliases in fields.items():
        col = choose(inv, aliases)
        if col:
            rename[col] = canonical
    cols = ['ticker_code'] + [c for c in rename if c != 'ticker_code']
    reduced = inv[cols].rename(columns=rename)
    out = targets.merge(reduced, on='ticker_code', how='left', validate='one_to_one', indicator='inventory_join')
    out['inventory_join'] = out['inventory_join'].astype(str)
    for c in ['first_observed','last_observed','observed_dates','internal_missing_candidates']:
        if c not in out:
            out[c] = ''
    out['observed_dates_num'] = pd.to_numeric(out['observed_dates'], errors='coerce')
    out['internal_missing_num'] = pd.to_numeric(out['internal_missing_candidates'], errors='coerce')
    out['last_observed_dt'] = pd.to_datetime(out['last_observed'], errors='coerce')
    # A ranking for manual research only; never label a stock as delisted.
    latest = pd.to_datetime('2026-09-02')  # end of source collection period, not current date
    out['days_before_collection_end'] = (latest - out['last_observed_dt']).dt.days
    out['research_priority'] = 'normal_review'
    out.loc[out['inventory_join'] != 'both', 'research_priority'] = 'inventory_join_failure'
    out.loc[out['last_observed_dt'].isna(), 'research_priority'] = 'missing_observation_date'
    out.loc[(out['days_before_collection_end'] > 30) & out['last_observed_dt'].notna(), 'research_priority'] = 'early_last_observation_review'
    out.loc[(out['internal_missing_num'] > 0) & (out['research_priority'] == 'normal_review'), 'research_priority'] = 'internal_gap_review'
    out['historical_listing_verified'] = False
    out['delisting_date_verified'] = False
    out['historical_type_verified'] = False
    out['interpretation_warning'] = '마지막 HTML 관측일은 상장폐지일 또는 최종 거래일을 의미하지 않음'
    args.out.mkdir(parents=True, exist_ok=True)
    full = args.out / 'step08e_113_observation_audit.csv'
    out.drop(columns=['last_observed_dt']).to_csv(full, index=False, encoding='utf-8-sig')
    priority = out.sort_values(['research_priority','days_before_collection_end'], ascending=[True,False])
    priority.drop(columns=['last_observed_dt']).to_csv(args.out / 'step08e_historical_review_queue.csv', index=False, encoding='utf-8-sig')
    counts = out.groupby(['review_group','research_priority'], dropna=False).size().reset_index(name='ticker_count')
    counts.to_csv(args.out / 'step08e_priority_summary.csv', index=False, encoding='utf-8-sig')
    pd.DataFrame([{
        'target_count':len(out), 'company_like_count':int((out.review_group==GROUPS[0]).sum()),
        'ambiguous_count':int((out.review_group==GROUPS[1]).sum()),
        'inventory_matched':int((out.inventory_join=='both').sum()),
        'inventory_unmatched':int((out.inventory_join!='both').sum()),
        'early_last_observation_over_30d':int((out.days_before_collection_end>30).sum()),
        'historical_type_verified':0,
        'official_delisting_verified':0,
    }]).to_csv(args.out / 'step08e_summary.csv', index=False, encoding='utf-8-sig')
    freq = out['research_priority'].value_counts()
    fig, ax = plt.subplots(figsize=(10,5))
    bars = ax.barh(freq.index[::-1], freq.values[::-1])
    for bar in bars:
        ax.text(bar.get_width()+0.3,bar.get_y()+bar.get_height()/2,str(int(bar.get_width())),va='center')
    ax.set_xlabel('Number of ticker codes')
    ax.set_title('Step 8-E: historical verification queue (not delisting evidence)')
    ax.set_xlim(0,max(freq.values)*1.17 if len(freq) else 1)
    fig.tight_layout()
    fig.savefig(args.out/'step08e_priority_summary.png',dpi=160)
    plt.close(fig)
    print('\n===== 8-E 과거 관측 기록 점검 =====')
    print('검증 대상:',len(out))
    print('인벤토리 매칭:',int((out.inventory_join=='both').sum()))
    print('인벤토리 미매칭:',int((out.inventory_join!='both').sum()))
    print('\n조사 우선순위:')
    print(freq.to_string())
    print('\n인벤토리 컬럼:',inv.columns.tolist())
    print('저장 위치:',args.out)
    print('주의: 상장폐지/과거 보통주 여부는 아직 공식 검증되지 않았습니다.')
    print('원본 HTML과 기존 CSV는 수정하지 않았습니다.')

if __name__ == '__main__':
    main()
