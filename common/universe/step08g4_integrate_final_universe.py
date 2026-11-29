#!/usr/bin/env python3
"""Step 8-G-4: integrate verified security-type decisions without modifying inputs.
Run: ~/stock_analysis/.venv/bin/python ~/step08g4_integrate_final_universe.py
"""
import argparse
from pathlib import Path
import pandas as pd

DECISIONS = {
    'EXCLUDE_BY_RESEARCH_SCOPE': 'EXCLUDED',
    'EXCLUDE_CONFIRMED_NONCOMMON': 'EXCLUDED',
    'EXTENSION_FOREIGN_COMMON': 'EXTENSION',
    'EXTENSION_DEPOSITARY_RECEIPT': 'EXTENSION',
}
OUTPUTS = {
    'master': 'step08g4_master_universe.csv',
    'baseline': 'step08g4_baseline_common.csv',
    'pending': 'step08g4_pending_historical.csv',
    'extension': 'step08g4_extension.csv',
    'excluded': 'step08g4_excluded.csv',
    'name_review': 'step08g4_name_review.csv',
    'summary': 'step08g4_summary.csv',
    'audit': 'step08g4_audit.txt',
}

def read_csv(path):
    if not path.is_file():
        raise FileNotFoundError(f'Missing input: {path}')
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding='utf-8-sig')

def check_unique(df, label):
    if 'code' not in df.columns:
        raise ValueError(f'{label}: missing code column')
    if df['code'].eq('').any() or df['code'].duplicated().any():
        raise ValueError(f'{label}: blank or duplicate codes')

def main():
    ap = argparse.ArgumentParser()
    root = Path.home() / 'stock_analysis'
    ap.add_argument('--master', type=Path, default=root/'step08g_corrected/step08g_master_universe_corrected.csv')
    ap.add_argument('--verified', type=Path, default=root/'step08g_corrected/step08g3_official_verification/step08g3_verified_61.csv')
    ap.add_argument('--out', type=Path, default=root/'step08g_final')
    args = ap.parse_args()
    master = read_csv(args.master)
    verified = read_csv(args.verified)
    check_unique(master, 'master')
    check_unique(verified, 'verified')
    for c in ['official_type', 'review_flags', 'classification', 'master_market', 'official_market']:
        if c not in master: raise ValueError(f'master missing {c}')
    for c in ['증권구분', '주식종류', 'step08g3_decision']:
        if c not in verified: raise ValueError(f'verified missing {c}')
    if len(master) != 4813 or len(verified) != 61:
        raise ValueError(f'Unexpected row counts: master={len(master)}, verified={len(verified)}')
    other = set(master.loc[master.official_type.eq('official_snapshot_other_type'), 'code'])
    if other != set(verified.code):
        raise ValueError(f'61-code mismatch: missing={sorted(other-set(verified.code))[:10]}, extra={sorted(set(verified.code)-other)[:10]}')
    if not verified.step08g3_decision.isin(DECISIONS).all():
        raise ValueError('Unknown step08g3 decision(s)')
    # Use verified decisions only for the 61 OTHER records. Never infer past common-stock status.
    v = verified.set_index('code')
    df = master.copy()
    df['step08g3_security_category'] = df.code.map(v['증권구분']).fillna('')
    df['step08g3_share_class'] = df.code.map(v['주식종류']).fillna('')
    df['step08g3_decision'] = df.code.map(v['step08g3_decision']).fillna('')
    df['final_group'] = 'PENDING_HISTORICAL_VERIFICATION'
    df.loc[df.official_type.eq('official_snapshot_common_stock'), 'final_group'] = 'BASELINE_COMMON'
    df.loc[df.official_type.eq('official_snapshot_preferred_stock'), 'final_group'] = 'EXCLUDED'
    for decision, group in DECISIONS.items():
        df.loc[df.step08g3_decision.eq(decision), 'final_group'] = group
    allowed_types = {'official_snapshot_common_stock','official_snapshot_preferred_stock',
                     'official_snapshot_other_type','requires_official_or_historical_review'}
    if not set(df.official_type).issubset(allowed_types):
        raise ValueError('Unexpected official_type values')
    expected = {'BASELINE_COMMON': 2586, 'PENDING_HISTORICAL_VERIFICATION': 2070,
                'EXTENSION': 22, 'EXCLUDED': 135}
    actual = df.final_group.value_counts().to_dict()
    if actual != expected:
        raise ValueError(f'Group counts unexpected: {actual} != {expected}')
    if df.review_flags.str.contains('MARKET_MISMATCH_REVIEW', regex=False).any():
        raise ValueError('Uncorrected market mismatch flags present')
    name_review = df[df.review_flags.str.contains('NAME_MISMATCH_REVIEW', regex=False)]
    if len(name_review) != 16:
        raise ValueError(f'Expected 16 name reviews; got {len(name_review)}')
    if '8F_delisting_evidence_status' in df:
        matched = int(df['8F_delisting_evidence_status'].eq('matched_in_export').sum())
        if matched != 202: raise ValueError(f'Expected 202 delisting matches; got {matched}')
    else: matched = -1
    if args.out.exists() and any((args.out/name).exists() for name in OUTPUTS.values()):
        raise FileExistsError(f'Output files already exist in {args.out}. Choose a new --out directory; no overwrite permitted.')
    args.out.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.out/OUTPUTS['master'], index=False, encoding='utf-8-sig')
    for key, group in [('baseline','BASELINE_COMMON'), ('pending','PENDING_HISTORICAL_VERIFICATION'),
                       ('extension','EXTENSION'), ('excluded','EXCLUDED')]:
        df[df.final_group.eq(group)].to_csv(args.out/OUTPUTS[key], index=False, encoding='utf-8-sig')
    name_review.to_csv(args.out/OUTPUTS['name_review'], index=False, encoding='utf-8-sig')
    summary = pd.DataFrame([{'final_group':k, 'count':v, 'pct':round(100*v/len(df), 3)} for k,v in expected.items()])
    summary.to_csv(args.out/OUTPUTS['summary'], index=False, encoding='utf-8-sig')
    audit = (f'Input master: {args.master}\nInput official 61: {args.verified}\n'
             f'Total: {len(df)}; unique codes: {df.code.nunique()}\n'
             f'Group counts: {actual}\nName mismatch reviews: {len(name_review)}\n'
             f'Historical delisting matches: {matched}\n'
             'BASELINE_COMMON means common in the official snapshot, NOT historically verified on every observation date.\n'
             'PENDING_HISTORICAL_VERIFICATION remains excluded from baseline, not presumed noncommon.\n'
             'No input CSV or original HTML was modified.\n')
    (args.out/OUTPUTS['audit']).write_text(audit, encoding='utf-8')
    print('8-G FINAL INTEGRATION COMPLETED')
    print(summary.to_string(index=False))
    print('Name review:', len(name_review), '| Delisting evidence matches:', matched)
    print('Output:', args.out)

if __name__ == '__main__': main()
