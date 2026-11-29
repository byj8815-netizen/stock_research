#!/usr/bin/env python3
"""8-G-2: triage 61 official_snapshot_other_type securities.
Read-only input; never modifies source files. Provisional name-based classification
is NOT legal/security-type verification. No changes to confirmed universe.
"""
import argparse
from pathlib import Path
import pandas as pd

DEFAULT_INPUT = Path.home() / 'stock_analysis/step08g_corrected/step08g_master_universe_corrected.csv'
DEFAULT_OUTPUT = Path.home() / 'stock_analysis/step08g_corrected/step08g2_other_type_review'


def triage(name, code):
    n = str(name).strip().replace(' ', '')
    c = str(code).strip().upper()
    if any(t in n for t in ('리츠', '리얼티', '인프라')):
        return 'REIT_INFRA_CANDIDATE', 'name_keyword', 'Review KRX security type and fund/REIT status; exclude only on evidence'
    if ('우' in n and (n.endswith('우') or '우B' in n or '1우' in n or '2우' in n or '3우' in n)):
        return 'PREFERRED_CANDIDATE', 'name_keyword', 'Check official share class; exclude if preferred stock verified'
    if c.startswith(('900', '950')):
        return 'FOREIGN_RELATED_CANDIDATE', 'code_prefix_only', 'Check legal security type, listing vehicle and historical status; do not auto-exclude'
    return 'UNRESOLVED_OTHER_TYPE', 'no_rule', 'Manual official security type review required'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', type=Path, default=DEFAULT_INPUT)
    ap.add_argument('--output-dir', type=Path, default=DEFAULT_OUTPUT)
    args = ap.parse_args()
    if not args.input.is_file():
        ap.error(f'Input not found: {args.input}')
    df = pd.read_csv(args.input, dtype=str, keep_default_na=False, encoding='utf-8-sig')
    needed = {'code', 'master_name', 'official_name', 'official_type', 'classification'}
    missing = needed - set(df.columns)
    if missing:
        ap.error(f'Missing columns: {sorted(missing)}')
    if len(df) != 4813 or df['code'].nunique() != 4813:
        ap.error('Master universe must have exactly 4,813 unique codes; aborting')
    other = df.loc[df['official_type'].eq('official_snapshot_other_type')].copy()
    if len(other) != 61:
        ap.error(f'Expected 61 other-type rows, got {len(other)}; aborting')
    result = [triage(r['official_name'] or r['master_name'], r['code']) for _, r in other.iterrows()]
    other['provisional_group'] = [x[0] for x in result]
    other['provisional_evidence'] = [x[1] for x in result]
    other['next_verification'] = [x[2] for x in result]
    other['official_detailed_type_verified'] = 'NO'
    other['final_research_decision'] = 'PENDING'
    other['verification_source'] = ''
    other['verification_date'] = ''
    other['verification_notes'] = ''
    summary = other.groupby('provisional_group', dropna=False).size().reset_index(name='count')
    assert summary['count'].sum() == 61
    args.output_dir.mkdir(parents=True, exist_ok=True)
    def save(data, name):
        path = args.output_dir / name
        if path.exists():
            raise SystemExit(f'Refusing to overwrite existing output: {path}')
        data.to_csv(path, index=False, encoding='utf-8-sig')
        print(f'Saved: {path}')
    save(other, 'step08g2_other_61_triage.csv')
    save(summary, 'step08g2_group_summary.csv')
    save(other[['code','master_name','official_name','provisional_group','official_detailed_type_verified','final_research_decision','verification_source','verification_date','verification_notes']], 'step08g2_manual_verification_template.csv')
    print('\n=== PROVISIONAL GROUPS (NOT VERIFIED) ===')
    print(summary.to_string(index=False))
    print('\nNo confirmed/pending/excluded master classification was changed.')
    print('Original HTML and existing CSVs were not modified.')

if __name__ == '__main__':
    main()
