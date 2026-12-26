#!/usr/bin/env python3
"""Step 8-F: compare downloaded delisting history with 8-E/8-C records.
Reads only; never changes source HTML or earlier CSVs.
"""
import argparse
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

HOME = Path.home()
BASE = HOME / 'stock_analysis'
END = pd.Timestamp('2026-09-02')
START = pd.Timestamp('2024-03-27')

def code(x):
    s = str(x).strip().upper()
    if s.endswith('.0') and s[:-2].isdigit(): s = s[:-2]
    return s.zfill(6) if s.isdigit() else s

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--official', required=True, help='Downloaded 상장폐지현황.xls (HTML-format XLS)')
    ap.add_argument('--output', default=str(BASE / 'step08_delisting_crosscheck'))
    args = ap.parse_args()
    out = Path(args.output).expanduser(); out.mkdir(parents=True, exist_ok=True)
    official = pd.read_html(args.official, encoding='cp949')[0]
    required = {'종목코드','회사명','폐지일자','폐지사유'}
    if not required.issubset(official.columns):
        raise ValueError(f'상장폐지 파일 컬럼 불일치: {official.columns.tolist()}')
    official['ticker_code'] = official['종목코드'].map(code)
    official['delisting_date'] = pd.to_datetime(official['폐지일자'], errors='coerce')
    official = official.rename(columns={'회사명':'delisted_company_name','폐지사유':'delisting_reason','비고':'delisting_note'})
    official['delisting_date_relation'] = official['delisting_date'].map(lambda d: 'unknown_date' if pd.isna(d) else ('before_research' if d < START else ('within_research' if d <= END else 'after_research')))
    official[['ticker_code','delisted_company_name','delisting_date','delisting_reason','delisting_note','delisting_date_relation']].to_csv(out/'step08f_official_delistings_clean.csv',index=False,encoding='utf-8-sig')
    a = pd.read_csv(BASE/'step08_historical_observation/step08e_113_observation_audit.csv', dtype=str).fillna('')
    full = pd.read_csv(BASE/'step08_cross_validation/step08c_full_audit.csv', dtype=str).fillna('')
    inventory = pd.read_csv(HOME/'stock_inventory_v2.csv', dtype=str).fillna('')
    for df in (a, full):
        if 'ticker_code' not in df: raise ValueError('ticker_code column missing')
        df['ticker_code'] = df['ticker_code'].map(code)
    inventory['ticker_code'] = inventory['code'].map(code) if 'code' in inventory else inventory['ticker_code'].map(code)
    cols = ['ticker_code','delisted_company_name','delisting_date','delisting_reason','delisting_note','delisting_date_relation']
    hist = official[cols].drop_duplicates('ticker_code')
    if hist['ticker_code'].duplicated().any(): raise ValueError('Official delisting codes not unique')
    def merge_with(df):
        result = df.merge(hist,on='ticker_code',how='left',validate='many_to_one',indicator='delisting_join')
        result['delisting_evidence_status'] = result['delisting_join'].map({'both':'matched_in_export','left_only':'not_found_in_export'}).astype(str)
        result['delisting_date'] = result['delisting_date'].dt.strftime('%Y-%m-%d').fillna('')
        return result
    audit113 = merge_with(a)
    auditall = merge_with(full)
    audit113.to_csv(out/'step08f_113_historical_audit.csv',index=False,encoding='utf-8-sig')
    auditall.to_csv(out/'step08f_all_4813_audit.csv',index=False,encoding='utf-8-sig')
    matches = auditall[auditall['delisting_evidence_status']=='matched_in_export'].copy()
    matches.to_csv(out/'step08f_all_matched_delistings.csv',index=False,encoding='utf-8-sig')
    official_not_in_inventory = official.loc[~official['ticker_code'].isin(inventory['ticker_code'])]
    official_not_in_inventory.to_csv(out/'step08f_official_not_in_inventory.csv',index=False,encoding='utf-8-sig')
    summary = pd.DataFrame([
        {'metric':'official_export_records','count':len(official)},
        {'metric':'official_export_unique_codes','count':official['ticker_code'].nunique()},
        {'metric':'review_113_records','count':len(audit113)},
        {'metric':'review_113_matched','count':(audit113['delisting_evidence_status']=='matched_in_export').sum()},
        {'metric':'review_113_not_found','count':(audit113['delisting_evidence_status']=='not_found_in_export').sum()},
        {'metric':'all_4813_matched','count':len(matches)},
        {'metric':'matched_within_research','count':(matches['delisting_date_relation']=='within_research').sum()},
        {'metric':'matched_after_research','count':(matches['delisting_date_relation']=='after_research').sum()},
        {'metric':'official_not_in_stock_inventory','count':len(official_not_in_inventory)}
    ])
    summary.to_csv(out/'step08f_summary.csv',index=False,encoding='utf-8-sig')
    grouped = audit113.groupby(['delisting_evidence_status','delisting_date_relation'],dropna=False).size().reset_index(name='ticker_count')
    grouped.to_csv(out/'step08f_113_match_breakdown.csv',index=False,encoding='utf-8-sig')
    fig,ax=plt.subplots(figsize=(8,4.5))
    vals = [(audit113['delisting_evidence_status']=='matched_in_export').sum(),(audit113['delisting_evidence_status']=='not_found_in_export').sum()]
    bars=ax.bar(['Matched in export','Not found in export'],vals)
    for b,v in zip(bars,vals): ax.text(b.get_x()+b.get_width()/2,v+1,str(v),ha='center')
    ax.set_ylabel('Ticker codes'); ax.set_title('Step 8-F: 113 review candidates vs delisting export')
    ax.set_ylim(0,max(vals)*1.15 if max(vals)>0 else 1)
    fig.tight_layout();fig.savefig(out/'step08f_113_match_chart.png',dpi=180);plt.close(fig)
    print('\n===== 8-F 상장폐지 자료 교차검증 =====')
    print(summary.to_string(index=False))
    print('\n113개 대상 세부 분류:')
    print(grouped.to_string(index=False))
    print('\n주의: 공식 목록에서 미발견 = 상장 유지 확정이 아님.')
    print('주의: 상장폐지 기록과 코드 일치는 과거 보통주 유형 확정이 아님.')
    print('주의: 공식 자료의 조회 시장/기간/범위에 따라 누락될 수 있음.')
    print('원본 HTML 및 기존 CSV 수정 없음.')
    print('저장 위치:',out)

if __name__=='__main__': main()
