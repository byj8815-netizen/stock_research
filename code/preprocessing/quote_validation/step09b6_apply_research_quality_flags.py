#!/usr/bin/env python3
"""9-B-6: non-destructive research eligibility and price discontinuity audit.

Reads 9-B-3 CSV; never changes HTML or previous outputs. Does not infer
corporate actions or calculate forward returns. Each run creates a new folder.
"""
import argparse
from datetime import datetime
from pathlib import Path
import pandas as pd

ROOT = Path.home() / 'stock_analysis' / 'step09b'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', type=Path, default=None)
    ap.add_argument('--output-root', type=Path, default=ROOT)
    ap.add_argument('--jump-threshold-pct', type=float, default=30.0,
                    help='Flag large observed close changes for review; not proof of corporate action')
    args = ap.parse_args()
    if args.jump_threshold_pct <= 0:
        ap.error('jump-threshold-pct must be positive')
    if args.input:
        src = args.input
    else:
        matches = sorted(ROOT.glob('continuous_*/step09b3_all_records.csv'), key=lambda p: p.stat().st_mtime)
        if not matches:
            ap.error('No continuous_*/step09b3_all_records.csv found; use --input')
        src = matches[-1]
    if not src.is_file():
        ap.error('Input file not found: ' + str(src))
    df = pd.read_csv(src, dtype={'code': 'string'}, keep_default_na=True)
    required = {'code','collection_date','trading_date','research_status','close','volume'}
    if not required.issubset(df.columns):
        ap.error('Missing columns: ' + ', '.join(sorted(required-set(df.columns))))
    df['code'] = df['code'].str.zfill(6)
    for c in ['close','volume','previous_close']:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors='coerce')
    df = df.sort_values(['code','collection_date'], kind='stable').reset_index(drop=True)
    df['prior_observed_close'] = df.groupby('code')['close'].shift()
    df['prior_collection_date'] = df.groupby('code')['collection_date'].shift()
    df['observed_close_change_pct'] = (df['close']/df['prior_observed_close']-1)*100
    df.loc[df['prior_observed_close'].le(0), 'observed_close_change_pct'] = float('nan')
    df['is_stale'] = df['collection_date'].ne(df['trading_date']) | df['research_status'].eq('STALE_COLLECTION_EXCLUDED')
    df['zero_volume'] = df['volume'].eq(0)
    df['zero_volume_price_change'] = df['zero_volume'] & df['prior_observed_close'].notna() & df['close'].ne(df['prior_observed_close'])
    df['large_price_jump_candidate'] = df['observed_close_change_pct'].abs().ge(args.jump_threshold_pct)
    df['corporate_action_candidate'] = df['zero_volume_price_change'] | df['large_price_jump_candidate']
    # Manual research note: price discontinuity candidate, not confirmed causation.
    df['manual_case_note'] = ''
    known = df['code'].eq('000300') & df['collection_date'].eq('2024-10-28')
    df.loc[known, 'manual_case_note'] = '2024-10-28 zero-volume price discontinuity; 2024 restructuring/stock action to verify from primary filing'
    df['event_eligible'] = (df['research_status'].eq('TRADED_VALID') & ~df['is_stale'] &
                            df['volume'].gt(0) & df['close'].gt(0) & ~df['corporate_action_candidate'])
    # Candidate date is blocked for any return crossing it; no blanket stock exclusion.
    df['return_boundary_review'] = df['corporate_action_candidate'] | df['is_stale'] | df['zero_volume']
    df['return_observation_eligible'] = (df['research_status'].eq('TRADED_VALID') &
                                        ~df['return_boundary_review'] & df['close'].gt(0))
    df['reason'] = ''
    def reason(r):
        reasons = []
        if r['is_stale']: reasons.append('STALE_COLLECTION')
        if r['zero_volume']: reasons.append('ZERO_VOLUME')
        if r['zero_volume_price_change']: reasons.append('ZERO_VOLUME_PRICE_CHANGE')
        if r['large_price_jump_candidate']: reasons.append('LARGE_PRICE_JUMP_REVIEW')
        if r['research_status'] not in ('TRADED_VALID','ZERO_VOLUME_NO_TRADE','STALE_COLLECTION_EXCLUDED'):
            reasons.append('OTHER_QUALITY_REVIEW')
        return ';'.join(reasons)
    df['reason'] = df.apply(reason, axis=1)
    out = args.output_root / ('quality_rules_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    out.mkdir(parents=True, exist_ok=False)
    df.to_csv(out/'step09b6_annotated_panel.csv', index=False, encoding='utf-8-sig')
    df.loc[df['corporate_action_candidate']].to_csv(out/'step09b6_price_discontinuity_candidates.csv', index=False, encoding='utf-8-sig')
    df.loc[~df['event_eligible']].to_csv(out/'step09b6_event_exclusions.csv', index=False, encoding='utf-8-sig')
    by_code = df.groupby(['code','name'] if 'name' in df else ['code'], dropna=False).agg(
        rows=('code','size'), event_eligible=('event_eligible','sum'),
        zero_volume=('zero_volume','sum'), price_discontinuity_candidates=('corporate_action_candidate','sum')
    ).reset_index()
    by_code.to_csv(out/'step09b6_by_code.csv', index=False, encoding='utf-8-sig')
    with (out/'step09b6_methodology.txt').open('x', encoding='utf-8') as f:
        f.write('9-B-6 exploratory quality rules\n')
        f.write('Original source and previous results: read only.\n')
        f.write('Corporate-action candidate is NOT confirmed corporate action.\n')
        f.write('Event eligibility: TRADED_VALID, same collection/trading date, volume>0, close>0, no candidate jump.\n')
        f.write('Candidate jump: zero-volume close change or absolute observed close change >= '+str(args.jump_threshold_pct)+'%.\n')
        f.write('Threshold is a preliminary QA heuristic, NOT a trading signal or official price-limit test.\n')
        f.write('Any future return crossing a flagged boundary must be withheld pending event review.\n')
        f.write('This script does NOT compute future returns or assert verified trading calendars.\n')
        f.write('Current KRX snapshot baseline has survivorship bias; prices are unadjusted.\n')
    print('=== STEP 9-B-6 RESEARCH QUALITY FLAGS ===')
    print('Input:',src)
    print('Rows:',len(df),'| Event eligible:',int(df['event_eligible'].sum()),
          '| Zero volume:',int(df['zero_volume'].sum()),
          '| Zero-volume price changes:',int(df['zero_volume_price_change'].sum()),
          '| All price-discontinuity candidates:',int(df['corporate_action_candidate'].sum()))
    for _, r in df[df['corporate_action_candidate']].iterrows():
        print('REVIEW',r['collection_date'],r['code'],r.get('name',''),
              'close=',r['close'],'volume=',r['volume'],
              'change_pct=',round(r['observed_close_change_pct'],2) if pd.notna(r['observed_close_change_pct']) else 'NA',
              'reason=',r['reason'])
    print('Output:',out)
    print('NO future returns. NO corporate actions confirmed. Source HTML and prior outputs unchanged.')

if __name__ == '__main__':
    main()
