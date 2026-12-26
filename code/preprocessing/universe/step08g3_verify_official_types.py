#!/usr/bin/env python3
"""8-G-3: verify 61 provisional securities against user-supplied KRX snapshot.
Read-only inputs; refuses to overwrite output files. Python 3.12 + pandas.
"""
import argparse
from pathlib import Path
import pandas as pd

DEFAULT_BASE = Path.home() / 'stock_analysis'

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--krx', required=True, type=Path, help='KRX CSV downloaded from KRX')
    ap.add_argument('--triage', type=Path, default=DEFAULT_BASE/'step08g_corrected/step08g2_other_type_review/step08g2_other_61_triage.csv')
    ap.add_argument('--out', type=Path, default=DEFAULT_BASE/'step08g_corrected/step08g3_official_verification')
    args = ap.parse_args()
    krx = pd.read_csv(args.krx, encoding='cp949', dtype=str, keep_default_na=False)
    triage = pd.read_csv(args.triage, dtype=str, keep_default_na=False)
    required = {'단축코드','증권구분','주식종류','시장구분','한글 종목약명'}
    assert required.issubset(krx.columns), f'KRX missing: {required-set(krx.columns)}'
    assert {'code','provisional_group'}.issubset(triage.columns)
    assert len(triage)==61 and triage.code.is_unique, 'Expected 61 unique triage codes'
    assert krx['단축코드'].is_unique, 'Duplicate KRX codes: investigate before joining'
    cols = ['단축코드','한글 종목약명','시장구분','증권구분','주식종류','상장일','표준코드']
    merged = triage.merge(krx[cols],left_on='code',right_on='단축코드',how='left',validate='one_to_one',indicator=True)
    assert (merged['_merge']=='both').all(), 'Some triage codes are missing in KRX snapshot'
    def decide(row):
        typ, kind = row['증권구분'],row['주식종류']
        if typ=='주권' and kind=='종류주권': return 'EXCLUDE_CONFIRMED_NONCOMMON'
        if typ in ('부동산투자회사','사회간접자본투융자회사','투자회사'): return 'EXCLUDE_BY_RESEARCH_SCOPE'
        if typ=='외국주권' and kind=='보통주': return 'EXTENSION_FOREIGN_COMMON'
        if typ=='주식예탁증권' and kind=='보통주': return 'EXTENSION_DEPOSITARY_RECEIPT'
        return 'PENDING_MANUAL_REVIEW'
    merged['step08g3_decision'] = merged.apply(decide,axis=1)
    merged['step08g3_source'] = args.krx.name
    merged['step08g3_basis'] = 'KRX snapshot security category and share class; scope-based decision, not historical verification'
    summary = merged.groupby(['증권구분','주식종류','step08g3_decision'],dropna=False).size().reset_index(name='count')
    assert len(merged)==61 and summary['count'].sum()==61
    args.out.mkdir(parents=True,exist_ok=True)
    outputs = [args.out/'step08g3_verified_61.csv',args.out/'step08g3_summary.csv',args.out/'step08g3_extension_22.csv']
    for p in outputs:
        if p.exists(): raise FileExistsError(f'Refusing to overwrite: {p}')
    merged.drop(columns=['_merge']).to_csv(outputs[0],index=False,encoding='utf-8-sig')
    summary.to_csv(outputs[1],index=False,encoding='utf-8-sig')
    merged[merged.step08g3_decision.str.startswith('EXTENSION_')].drop(columns=['_merge']).to_csv(outputs[2],index=False,encoding='utf-8-sig')
    print(summary.to_string(index=False));print('\nSaved:',*[str(p) for p in outputs],sep='\n')
    print('Existing 8-G master/classification files were not modified.')

if __name__=='__main__': main()
