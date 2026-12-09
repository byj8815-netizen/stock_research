#!/usr/bin/env python3
"""Step 9-B-5: audit zero-volume price changes in existing panel CSV.
Reads ONLY existing outputs; writes new timestamped audit folder under ~/stock_analysis.
No corporate-action classification is inferred from price data alone.
"""
from pathlib import Path
from datetime import datetime
import argparse
import pandas as pd

BASE = Path.home() / 'stock_analysis' / 'step09b'

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', type=Path, default=None, help='step09b3_all_records.csv')
    args = ap.parse_args()
    if args.input is None:
        candidates = sorted(BASE.glob('continuous_*/step09b3_all_records.csv'), key=lambda p: p.stat().st_mtime)
        if not candidates:
            ap.error('No step09b3_all_records.csv found. Supply --input.')
        src = candidates[-1]
    else:
        src = args.input
    df = pd.read_csv(src, dtype={'code': str})
    required = {'code','collection_date','close','volume'}
    if not required.issubset(df.columns):
        ap.error(f'Missing required columns: {required - set(df.columns)}')
    for col in ['close','volume','previous_close','open','high','low']:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce')
    df['code'] = df['code'].astype(str).str.zfill(6)
    df = df.sort_values(['code','collection_date'], kind='stable').copy()
    df['prior_observed_close'] = df.groupby('code')['close'].shift(1)
    df['prior_collection_date'] = df.groupby('code')['collection_date'].shift(1)
    df['observed_close_change_pct'] = (df['close'] / df['prior_observed_close'] - 1) * 100
    df.loc[df['prior_observed_close'].isna() | (df['prior_observed_close'] <= 0), 'observed_close_change_pct'] = float('nan')
    df['zero_volume'] = df['volume'].eq(0)
    df['zero_volume_close_changed'] = df['zero_volume'] & df['prior_observed_close'].notna() & df['close'].ne(df['prior_observed_close'])
    df['zero_volume_after_trade'] = df['zero_volume'] & df.groupby('code')['volume'].shift(1).gt(0)
    df['needs_corporate_action_review'] = df['zero_volume_close_changed']
    out = BASE / ('zero_volume_audit_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    out.mkdir(parents=True, exist_ok=False)
    df.to_csv(out/'step09b5_all_audited.csv', index=False, encoding='utf-8-sig')
    changes = df[df['zero_volume_close_changed']].copy()
    changes.to_csv(out/'step09b5_zero_volume_price_changes.csv', index=False, encoding='utf-8-sig')
    zero = df[df['zero_volume']].copy()
    zero.to_csv(out/'step09b5_zero_volume_records.csv', index=False, encoding='utf-8-sig')
    per_code = (df.groupby('code', as_index=False).agg(observations=('close','size'),zero_volume_days=('zero_volume','sum'),zero_volume_price_changes=('zero_volume_close_changed','sum')))
    per_code.to_csv(out/'step09b5_by_code.csv', index=False, encoding='utf-8-sig')
    target = df[df['code'].eq('000300')]
    target.to_csv(out/'step09b5_000300_timeline.csv', index=False, encoding='utf-8-sig')
    print('=== STEP 9-B-5 ZERO-VOLUME PRICE-CHANGE AUDIT ===')
    print('Input:', src)
    print('Rows:',len(df),'| Zero-volume:',len(zero),'| Zero-volume price changes:',len(changes))
    for _, r in changes.iterrows():
        print('REVIEW',r['collection_date'],r['code'],r.get('name',''), 'prior=',r['prior_observed_close'],'close=',r['close'],'change_pct=',round(r['observed_close_change_pct'],2),'volume=',r['volume'])
    print('=== CODE 000300 TIMELINE ===')
    for _, r in target.iterrows():
        print(r['collection_date'], 'close=',r['close'], 'volume=',r['volume'], 'prev_html=',r.get('previous_close','NA'), 'prior_observed=',r['prior_observed_close'], 'pct=', round(r['observed_close_change_pct'],2) if pd.notna(r['observed_close_change_pct']) else 'NA')
    print('Output:',out)
    print('CAUTION: Price changes with zero volume are audit flags, NOT confirmed corporate actions or tradable returns.')
    print('READ ONLY: HTML and prior analysis outputs unchanged.')

if __name__ == '__main__':
    main()
