#!/usr/bin/env python3
"""Step 8-D: triage unmatched unverified instruments; does not certify instrument types.
Reads Step 8-C audit only. Never writes to source HTML or earlier CSVs.
"""
from pathlib import Path
import argparse
import re
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

INPUT_DEFAULT = Path.home() / 'stock_analysis/step08_cross_validation/step08c_full_audit.csv'
OUTPUT_DEFAULT = Path.home() / 'stock_analysis/step08_historical_triage'

# Heuristic only. In particular, six-character alphanumeric codes are not proof of ETF status.
FUND_WORDS = re.compile(r'(액티브|채권혼합|커버드콜|레버리지|인버스|선물|ETF|ETN|인덱스|국채|회사채|나스닥|S&P\s*500|미국배당|미국채|TOP\s*\d+)', re.I)
BRAND_WORDS = re.compile(r'^(KODEX|TIGER|ACE|RISE|SOL|PLUS|KoAct|TIME|WON|HANARO|KBSTAR|ARIRANG|KINDEX|FOCUS|KIWOOM|1Q|HK\s)', re.I)

def triage(row):
    code = str(row['ticker_code']).strip().upper()
    name = str(row['name']).strip()
    reasons = []
    if FUND_WORDS.search(name): reasons.append('fund_like_name_keyword')
    if BRAND_WORDS.search(name): reasons.append('fund_like_brand_prefix')
    if re.fullmatch(r'[0-9A-Z]{6}', code) and not code.isdigit():
        reasons.append('alphanumeric_code_not_proof')
    if reasons and ('fund_like_name_keyword' in reasons or 'fund_like_brand_prefix' in reasons):
        return 'fund_like_needs_official_check', ';'.join(reasons)
    if code.isdigit() and len(code) == 6:
        return 'company_like_needs_historical_check', 'numeric_code_only_not_proof'
    return 'ambiguous_needs_manual_check', ';'.join(reasons) or 'no_strong_name_signal'

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', type=Path, default=INPUT_DEFAULT)
    parser.add_argument('--out', type=Path, default=OUTPUT_DEFAULT)
    args = parser.parse_args()
    if not args.input.is_file():
        raise SystemExit(f'입력 파일 없음: {args.input}')
    df = pd.read_csv(args.input, dtype=str, keep_default_na=False)
    required = {'ticker_code','name','market','provisional_category','step08c_status'}
    missing = required - set(df.columns)
    if missing:
        raise SystemExit(f'필수 컬럼 없음: {sorted(missing)}')
    target = df.loc[(df['step08c_status']=='requires_official_or_historical_review') & (df['provisional_category']=='unverified')].copy()
    target['review_group'], target['triage_reason'] = zip(*target.apply(triage, axis=1)) if len(target) else ([], [])
    args.out.mkdir(parents=True, exist_ok=True)
    target.to_csv(args.out/'step08d_all_212_triage.csv', index=False, encoding='utf-8-sig')
    target.loc[target['review_group']=='company_like_needs_historical_check'].to_csv(args.out/'step08d_company_like_review.csv',index=False,encoding='utf-8-sig')
    target.loc[target['review_group']=='fund_like_needs_official_check'].to_csv(args.out/'step08d_fund_like_review.csv',index=False,encoding='utf-8-sig')
    target.loc[target['review_group']=='ambiguous_needs_manual_check'].to_csv(args.out/'step08d_ambiguous_review.csv',index=False,encoding='utf-8-sig')
    summary = target.groupby('review_group',dropna=False).size().reset_index(name='ticker_count').sort_values('ticker_count',ascending=False)
    summary.to_csv(args.out/'step08d_triage_summary.csv',index=False,encoding='utf-8-sig')
    plt.rcParams['font.family'] = ['DejaVu Sans']
    fig,ax=plt.subplots(figsize=(10,4.5))
    ax.barh(summary['review_group'], summary['ticker_count'])
    ax.invert_yaxis(); ax.set_xlabel('Number of ticker codes'); ax.set_title('Step 8-D: heuristic review groups (not official classification)')
    for i,v in enumerate(summary['ticker_count']): ax.text(v+0.5,i,str(v),va='center')
    fig.tight_layout(); fig.savefig(args.out/'step08d_triage_summary.png',dpi=160); plt.close(fig)
    print('===== 8-D 미검증 종목 1차 분류 =====')
    print('대상 종목:',len(target))
    print(summary.to_string(index=False))
    print('\n주의: 휴리스틱 조사 우선순위이며 공식 종목 유형/상장폐지 여부 확정이 아닙니다.')
    print('저장 위치:',args.out)
    print('원본 HTML 및 이전 단계 CSV는 수정하지 않았습니다.')

if __name__ == '__main__': main()
