#!/usr/bin/env python3
"""Integrated pilot: event study on existing 9-C-1 panel; read-only inputs.
Descriptive pilot only: collection-date inferred trading calendar, unadjusted prices,
current-snapshot survivorship bias. Incomplete collection dates break event windows.
"""
import argparse
from pathlib import Path
from datetime import datetime
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

HOME=Path.home()
ROOT=HOME/'stock_analysis/step09b'

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--input',type=Path,help='9-C-1 step09c1_all_records.csv; default latest expanded')
    ap.add_argument('--root',type=Path,default=ROOT)
    ap.add_argument('--lookback',type=int,default=20)
    ap.add_argument('--min-history',type=int,default=15)
    args=ap.parse_args()
    if args.input is None:
        candidates=sorted(args.root.glob('expanded_*/step09c1_all_records.csv'))
        if not candidates: ap.error('No expanded 9-C-1 CSV found')
        args.input=candidates[-1]
    df=pd.read_csv(args.input,dtype={'code':str},encoding='utf-8-sig')
    required={'collection_date','trading_date','code','close','volume','research_status'}
    if not required.issubset(df.columns): ap.error('Missing columns: '+str(required-set(df.columns)))
    df['code']=df['code'].str.zfill(6)
    df['close']=pd.to_numeric(df['close'],errors='coerce')
    df['volume']=pd.to_numeric(df['volume'],errors='coerce')
    df['collection_date']=pd.to_datetime(df['collection_date'],errors='coerce')
    df['trading_date']=pd.to_datetime(df['trading_date'],errors='coerce')
    cohort=df['code'].nunique()
    # Exclude stale-only dates. Dates with incomplete cohort break event windows.
    by_date=df.groupby('collection_date').agg(n_codes=('code','nunique'),valid=('research_status',lambda s:(s=='TRADED_VALID').sum()),stale=('research_status',lambda s:(s=='STALE_COLLECTION_EXCLUDED').sum()))
    by_date['incomplete']=by_date['n_codes']<cohort
    by_date['stale_only']=by_date['stale']==by_date['n_codes']
    by_date['usable_calendar']=~(by_date['incomplete']|by_date['stale_only'])
    cal=by_date[by_date['usable_calendar']].index.sort_values()
    # Segment boundary whenever an incomplete date intervenes; holidays do not break continuity.
    all_dates=by_date.index.sort_values()
    segment={}; seg=0
    for dt in all_dates:
        if by_date.loc[dt,'incomplete']: seg+=1
        if by_date.loc[dt,'usable_calendar']: segment[dt]=seg
    cal_index={dt:i for i,dt in enumerate(cal)}
    clean=df[(df['research_status']=='TRADED_VALID') & (df['collection_date']==df['trading_date']) & df['collection_date'].isin(cal)].copy()
    clean=clean.drop_duplicates(['code','collection_date'],keep=False)
    clean['segment']=clean['collection_date'].map(segment)
    # Preserve the complete common calendar; no skipping missing/zero-volume dates to manufacture horizons.
    full=pd.MultiIndex.from_product([sorted(df['code'].unique()),cal],names=['code','collection_date'])
    p=clean.set_index(['code','collection_date'])[['close','volume','segment']].reindex(full).reset_index()
    p['segment']=p['collection_date'].map(segment)
    p=p.sort_values(['code','collection_date']).reset_index(drop=True)
    p['valid_trade']=(p['close']>0)&(p['volume']>0)
    # Use previous N calendar observations only; require at least min_history strictly positive volume days.
    g=p.groupby('code',sort=False)
    prior_vol=g['volume'].shift(1)
    p['baseline_vol']=prior_vol.groupby(p['code']).transform(lambda s:s.rolling(args.lookback,min_periods=args.min_history).mean())
    p['prior_valid_n']=prior_vol.where(prior_vol>0).groupby(p['code']).transform(lambda s:s.rolling(args.lookback,min_periods=args.min_history).count())
    p['volume_ratio']=p['volume']/p['baseline_vol'].replace(0,np.nan)
    p['event_candidate']=p['valid_trade']&(p['prior_valid_n']>=args.min_history)&(p['baseline_vol']>0)
    # Mark lookback crossing partial-collection boundary as ineligible.
    for k in range(1,args.lookback+1):
        prev_seg=g['segment'].shift(k)
        if k==args.lookback:
            p['lookback_same_segment']=(p['segment']==prev_seg)
    p['event_candidate'] &= p['lookback_same_segment'].fillna(False)
    for h in [1,3,5,10]:
        next_close=g['close'].shift(-h)
        next_seg=g['segment'].shift(-h)
        # A future zero-volume day or missing observation invalidates the entire path.
        path_ok=pd.Series(True,index=p.index)
        for j in range(1,h+1):
            path_ok &= g['valid_trade'].shift(-j).fillna(False).astype(bool)
        p[f'ret_{h}d']=np.where(p['event_candidate'] & path_ok & (p['segment']==next_seg),next_close/p['close']-1,np.nan)
    events=p[p['event_candidate'] & (p['volume_ratio']>=2)].copy()
    events['spike_band']=pd.cut(events['volume_ratio'],[2,3,5,np.inf],right=False,labels=['2x–<3x','3x–<5x','5x+'])
    summaries=[]
    for threshold in [2,3,5]:
        sample=events[events['volume_ratio']>=threshold]
        for h in [1,3,5,10]:
            x=sample[f'ret_{h}d'].dropna()
            summaries.append({'threshold':threshold,'horizon_days':h,'events_raw':len(sample),'events_valid_return':len(x),'mean_return_pct':x.mean()*100 if len(x) else np.nan,'median_return_pct':x.median()*100 if len(x) else np.nan,'positive_share_pct':(x>0).mean()*100 if len(x) else np.nan})
    summary=pd.DataFrame(summaries)
    out=args.root/('integrated_event_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    out.mkdir(parents=True,exist_ok=False)
    p.to_csv(out/'analysis_panel.csv',index=False,encoding='utf-8-sig')
    events.to_csv(out/'volume_spike_events.csv',index=False,encoding='utf-8-sig')
    summary.to_csv(out/'event_return_summary.csv',index=False,encoding='utf-8-sig')
    by_date.to_csv(out/'collection_date_quality.csv',encoding='utf-8-sig')
    plt.figure(figsize=(9,4.5))
    counts=events['spike_band'].value_counts().reindex(['2x–<3x','3x–<5x','5x+'],fill_value=0)
    plt.bar(range(len(counts)),counts.values)
    plt.xticks(range(len(counts)),['2 to <3x','3 to <5x','5x+'])
    plt.ylabel('Events');plt.title('Volume spike counts (pilot)');plt.tight_layout()
    plt.savefig(out/'volume_spike_counts.png',dpi=160);plt.close()
    plt.figure(figsize=(9,4.5))
    for t in [2,3,5]:
        s=summary[summary['threshold']==t]
        plt.plot(s['horizon_days'],s['mean_return_pct'],marker='o',label=f'>={t}x')
    plt.axhline(0,color='gray',lw=1);plt.xticks([1,3,5,10]);plt.xlabel('Future collection-calendar trading days');plt.ylabel('Mean return (%)');plt.title('Unadjusted pilot forward returns');plt.legend();plt.tight_layout()
    plt.savefig(out/'mean_forward_returns.png',dpi=160);plt.close()
    (out/'limitations.txt').write_text('PRELIMINARY ONLY. Calendar inferred from collection dates, not official KRX. Incomplete collection dates break event windows. Unadjusted prices; corporate actions not verified. 2026 snapshot baseline has survivorship bias. Repeated/overlapping events are dependent; no statistical significance inference. Volume baseline uses prior 20 eligible-calendar observations and requires 15 positive-volume observations; event needs full 20-date history in same collection segment. Future returns require every intervening observation to be valid and same segment. No source files modified.\n',encoding='utf-8')
    print('=== INTEGRATED VOLUME SPIKE PILOT ===')
    print('Input:',args.input,'| cohort:',cohort,'| usable dates:',len(cal))
    print('Incomplete collection dates:',[x.strftime('%Y-%m-%d') for x in by_date.index[by_date['incomplete']]])
    print('Stale-only dates:',[x.strftime('%Y-%m-%d') for x in by_date.index[by_date['stale_only']]])
    print('Event candidates:',int(p['event_candidate'].sum()),'| >=2x events:',len(events))
    print(summary.to_string(index=False))
    print('Output:',out)
    print('CAUTION: exploratory unadjusted 60-stock pilot; not causal or generalizable.')
if __name__=='__main__': main()
