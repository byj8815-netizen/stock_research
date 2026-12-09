#!/usr/bin/env python3
"""Read-only, resumable full-universe volume spike event study.

Inputs: /mnt/data/stock/ and step08g4_master_universe.csv, existing validated
step09a3/step09b1 parser helpers. Outputs: new ~/stock_analysis/full_volume_research/RUN_NAME.
No original or prior outputs are written. Inference is descriptive, not causal.
"""
import argparse, csv, importlib.util, json, re, sys
from pathlib import Path
from datetime import datetime
from collections import Counter
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

COLS=['collection_date','trading_date','code','name','market','close','volume','status','flags','source_file']

def module(path, name):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m

def write_rows(path, rows):
    with path.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=COLS,extrasaction='ignore');w.writeheader();w.writerows(rows)

def get_dates(source, start, end, limit):
    dates=sorted(p for p in source.iterdir() if p.is_dir() and re.fullmatch(r'\d{4}-\d{2}-\d{2}',p.name) and start<=p.name<=end)
    return dates[:limit] if limit else dates

def parse_day(folder, codes, parser, helper):
    rows=[]; seen=Counter(); files=0
    for file in folder.iterdir():
        if file.suffix.lower()!='.html':continue
        files+=1
        code=helper.stock_code(file.stem)
        if code not in codes:continue
        try:
            data=parser.parse_file(file)
            trading=helper.quote_date_from_html(file)
            status, flags=helper.classify(data,code,trading)
            if trading!=folder.name and trading:
                status='STALE_COLLECTION_EXCLUDED' if not flags or flags=={'OHLC_INCONSISTENT'} else 'REVIEW_OTHER_FLAGS'
            if data.get('volume')==0 and data.get('close') and all(data.get(k)==0 for k in ('open','high','low')):
                status='STALE_COLLECTION_EXCLUDED' if trading!=folder.name else 'ZERO_VOLUME_NO_TRADE'
            flags=';'.join(sorted(flags))
        except Exception as exc:
            data={};trading='';status='PARSE_ERROR';flags=type(exc).__name__
        rows.append(dict(collection_date=folder.name,trading_date=trading,code=code,name=data.get('name'),
                         market=data.get('market'),close=data.get('close'),volume=data.get('volume'),
                         status=status,flags=flags,source_file=str(file)))
        seen[code]+=1
    for r in rows:
        if seen[r['code']]>1:r['status']='DUPLICATE_CODE_COLLECTION_DATE'
    return rows,files

def extract(args,run,dates,codes,parser,helper):
    shards=run/'daily_shards';shards.mkdir(exist_ok=True)
    audit=[]
    for i,d in enumerate(dates,1):
        shard=shards/(d.name+'.csv');meta=shards/(d.name+'.json')
        if shard.exists() and meta.exists():
            item=json.loads(meta.read_text(encoding='utf-8'))
        else:
            if shard.exists() or meta.exists():raise RuntimeError('Incomplete shard pair: '+d.name)
            rows,files=parse_day(d,codes,parser,helper)
            write_rows(shard,rows)
            item=dict(date=d.name,files=files,rows=len(rows),statuses=dict(Counter(r['status'] for r in rows)))
            meta.write_text(json.dumps(item,ensure_ascii=False),encoding='utf-8')
        audit.append(item)
        if i%25==0 or i==len(dates):print(f'  추출: {i}/{len(dates)} 날짜 완료',flush=True)
    return pd.DataFrame(audit)

def analyze(args,run,audit,dates,codes,markets):
    n=len(dates)
    audit=audit.set_index('date').reindex([d.name for d in dates])
    # A local collection anomaly is inferred from file counts, not from stock prices.
    rolling=audit['files'].astype(float).rolling(11,center=True,min_periods=3).median()
    audit['partial']=audit['files']<rolling*args.min_coverage
    frames=[]
    for d in dates:
        f=pd.read_csv(run/'daily_shards'/(d.name+'.csv'),dtype={'code':str},encoding='utf-8-sig',low_memory=False)
        frames.append(f)
    df=pd.concat(frames,ignore_index=True)
    df['close']=pd.to_numeric(df['close'],errors='coerce');df['volume']=pd.to_numeric(df['volume'],errors='coerce')
    df['collection_date']=pd.to_datetime(df['collection_date'],errors='coerce')
    df['trading_date']=pd.to_datetime(df['trading_date'],errors='coerce')
    df['code']=df['code'].str.upper().str.zfill(6)
    df['market_master']=df['code'].map(markets)
    # Stale-only collection dates are not trading days. A 90% stale threshold is conservative.
    stale=df.groupby(df['collection_date'].dt.strftime('%Y-%m-%d')).agg(
        n=('status','size'),stale=('status',lambda x:x.eq('STALE_COLLECTION_EXCLUDED').sum()))
    audit['stale_only']=(stale['stale']/stale['n']).fillna(0)>=.9
    audit['usable']=~(audit['partial']|audit['stale_only'])
    audit.to_csv(run/'collection_quality.csv',encoding='utf-8-sig')
    cal=pd.to_datetime(audit.index[audit['usable']]); cal=cal.sort_values()
    if len(cal)<args.lookback+11:raise RuntimeError('Not enough usable dates for lookback and horizons')
    # A partial collection day breaks a continuous history window; stale-only holidays do not.
    segment={};seg=0
    for date,row in audit.iterrows():
        if row['partial']:seg+=1
        if row['usable']:segment[pd.Timestamp(date)]=seg
    df=df[df['collection_date'].isin(cal)].copy()
    df=df[(df['trading_date']==df['collection_date']) & df['status'].isin(['TRADED_VALID','ZERO_VOLUME_NO_TRADE'])]
    duplicate=df.duplicated(['code','collection_date'],keep=False)
    duplicate_count=int(duplicate.sum());df=df[~duplicate]
    df=df.drop_duplicates(['code','collection_date'])
    # Preserve missing dates and zero-volume rows: never compress to 'next available trade'.
    panel=pd.MultiIndex.from_product([sorted(codes),cal],names=['code','collection_date']).to_frame(index=False)
    panel=panel.merge(df[['code','collection_date','close','volume','status']],on=['code','collection_date'],how='left',validate='one_to_one')
    panel=panel.sort_values(['code','collection_date']).reset_index(drop=True)
    panel['segment']=panel['collection_date'].map(segment)
    panel['valid_trade']=panel['status'].eq('TRADED_VALID')&(panel['close']>0)&(panel['volume']>0)
    g=panel.groupby('code',sort=False)
    # Conservative unadjusted-price discontinuity screen: >50% jump between adjacent valid quotes,
    # or ANY price change where either endpoint has zero volume. Not proof of corporate action.
    prev_close=g['close'].shift(1);prev_vol=g['volume'].shift(1)
    adjacent=(g['segment'].shift(1)==panel['segment']) & prev_close.gt(0) & panel['close'].gt(0)
    pct=(panel['close']/prev_close-1).abs()
    panel['discontinuity']=adjacent & ((pct>.50)|((panel['volume'].fillna(0).eq(0)|prev_vol.fillna(0).eq(0)) & pct.gt(1e-10)))
    panel.loc[panel['discontinuity'],['code','collection_date','close','volume','segment']].to_csv(run/'price_discontinuity_review.csv',index=False,encoding='utf-8-sig')
    # Each lookback must contain N consecutive, valid, positive-volume observations and no discontinuity.
    # 20 valid observations, not 15/20, is the strict full-research setting.
    shifted=g['volume'].shift(1)
    roll=shifted.groupby(panel['code']).transform(lambda s:s.rolling(args.lookback,min_periods=args.lookback).mean())
    panel['volume_ratio']=panel['volume']/roll.replace(0,np.nan)
    history_ok=pd.Series(True,index=panel.index)
    for k in range(1,args.lookback+1):
        history_ok &= g['valid_trade'].shift(k).fillna(False).astype(bool)
        history_ok &= g['segment'].shift(k).eq(panel['segment'])
        history_ok &= ~g['discontinuity'].shift(k).fillna(False).astype(bool)
    panel['event_eligible']=panel['valid_trade'] & history_ok & ~panel['discontinuity'] & roll.gt(0)
    for h in [1,3,5,10]:
        path_ok=pd.Series(True,index=panel.index)
        for k in range(1,h+1):
            path_ok &= g['valid_trade'].shift(-k).fillna(False).astype(bool)
            path_ok &= g['segment'].shift(-k).eq(panel['segment'])
            path_ok &= ~g['discontinuity'].shift(-k).fillna(False).astype(bool)
        panel[f'ret_{h}d']=((g['close'].shift(-h)/panel['close'])-1).where(panel['event_eligible']&path_ok)
    events=panel[panel['event_eligible'] & panel['volume_ratio'].ge(2)].copy()
    events['market']=events['code'].map(markets).fillna('UNKNOWN')
    # Save full event list and statistics. Use cluster bootstrap by stock, not independent-event t-tests.
    events.to_csv(run/'volume_spike_events.csv',index=False,encoding='utf-8-sig')
    summary=[];rng=np.random.default_rng(20261115)
    for market in ['ALL','KOSPI','KOSDAQ']:
        e=events if market=='ALL' else events[events['market'].str.contains(market,case=False,na=False)]
        for threshold in [2,3,5]:
            s=e[e['volume_ratio']>=threshold]
            for h in [1,3,5,10]:
                x=s[['code',f'ret_{h}d']].dropna(); vals=x.iloc[:,1].to_numpy(dtype=float)
                result=dict(market=market,threshold=threshold,horizon=h,events_raw=len(s),n=len(vals),
                    mean_pct=float(vals.mean()*100) if len(vals) else np.nan,
                    median_pct=float(np.median(vals)*100) if len(vals) else np.nan,
                    positive_pct=float((vals>0).mean()*100) if len(vals) else np.nan,
                    unique_stocks=x['code'].nunique(),ci_low_pct=np.nan,ci_high_pct=np.nan,
                    p_bootstrap_two_sided=np.nan)
                if len(vals)>=10 and x['code'].nunique()>=5:
                    groups=[a.iloc[:,1].to_numpy(dtype=float) for _,a in x.groupby('code')]
                    m=len(groups);means=[]
                    for _ in range(args.bootstrap):
                        ids=rng.integers(0,m,size=m)
                        sample=np.concatenate([groups[j] for j in ids]);means.append(sample.mean()*100)
                    means=np.asarray(means)
                    result['ci_low_pct'],result['ci_high_pct']=np.quantile(means,[.025,.975])
                    result['p_bootstrap_two_sided']=min(1.,2*min(np.mean(means<=0),np.mean(means>=0)))
                summary.append(result)
    res=pd.DataFrame(summary);res.to_csv(run/'event_return_summary.csv',index=False,encoding='utf-8-sig')
    # Chart data and PNGs: no chart relies on hidden aggregation.
    counts=events.assign(band=pd.cut(events['volume_ratio'],[2,3,5,np.inf],right=False,labels=['2-<3x','3-<5x','5x+']))['band'].value_counts().reindex(['2-<3x','3-<5x','5x+'],fill_value=0)
    counts.rename_axis('band').reset_index(name='count').to_csv(run/'chart_spike_counts.csv',index=False,encoding='utf-8-sig')
    plt.figure(figsize=(8,4));plt.bar(counts.index.astype(str),counts.values);plt.ylabel('Events');plt.title('Volume spike events');plt.tight_layout();plt.savefig(run/'volume_spike_counts.png',dpi=160);plt.close()
    chart=res[res['market']=='ALL'][['threshold','horizon','mean_pct','n']];chart.to_csv(run/'chart_mean_returns.csv',index=False,encoding='utf-8-sig')
    plt.figure(figsize=(8,4))
    for t in [2,3,5]:
        sub=chart[chart.threshold==t];plt.plot(sub.horizon,sub.mean_pct,marker='o',label=f'>={t}x')
    plt.axhline(0,color='gray',lw=1);plt.xticks([1,3,5,10]);plt.ylabel('Mean return (%)');plt.xlabel('Future trading-calendar observations');plt.legend();plt.tight_layout();plt.savefig(run/'mean_forward_returns.png',dpi=160);plt.close()
    # Save light audit instead of gigantic expanded full panel CSV; events retain input variables.
    panel.groupby('collection_date').agg(valid=('valid_trade','sum'),eligible=('event_eligible','sum'),discontinuities=('discontinuity','sum')).to_csv(run/'panel_daily_quality.csv',encoding='utf-8-sig')
    (run/'methodology_and_limitations.txt').write_text(
        'Research: baseline KRX 2026 snapshot common stocks only (survivorship bias).\n'
        'Trading calendar inferred from collection folders and quote dates, NOT independently KRX-verified.\n'
        f'Partial dates: local 11-folder median file count * {args.min_coverage}.\n'
        f'Event: current volume / preceding {args.lookback} consecutive valid positive-volume observations, excluding current.\n'
        'Future returns: 1/3/5/10 common-calendar observations, all intervening quotes valid and same complete-collection segment.\n'
        'Unadjusted price. >50% adjacent price jump or zero-volume price change is quarantined; other corporate actions may remain.\n'
        'Bootstrap resamples stocks (not events); exploratory 95% CI and approximate two-sided p; overlapping events, market regime and multiple testing are not fully controlled.\n'
        'This is association, NOT proof of causality or an implementable trading strategy. No transaction costs or market-adjusted returns.\n'
        'Inputs are read only. All outputs isolated in new run directory.\n',encoding='utf-8')
    print('\n=== FULL VOLUME RESEARCH SUMMARY ===')
    print(f'종목 {len(codes):,} | 수집 폴더 {n:,} | 분석 가능 날짜 {len(cal):,} | 부분 수집 {int(audit.partial.sum())} | 이전 시세 날짜 {int(audit.stale_only.sum())}')
    print(f'이벤트 2배 이상 {len(events):,} | 3배 이상 {int(events.volume_ratio.ge(3).sum()):,} | 5배 이상 {int(events.volume_ratio.ge(5).sum()):,}')
    print(f'가격 불연속 검토 {int(panel.discontinuity.sum()):,} | 중복 관측치 제외 {duplicate_count:,}')
    print('전체시장 평균 수익률(%) / 유효 사건 수:')
    for t in [2,3,5]:
        x=res[(res.market=='ALL')&(res.threshold==t)]
        print(f'  {t}배:', ' | '.join(f'{int(r.horizon)}일 {r.mean_pct:+.2f}% (n={int(r.n)})' if r.n else f'{int(r.horizon)}일 N/A' for r in x.itertuples()))
    print('상세 통계·시장별 결과·신뢰구간·그래프는 저장 파일 확인')
    print('저장:',run)
    print('주의: 수정주가/생존편향/거래소 공식 달력 미검증. 인과관계 확정 불가.')

def main():
    ap=argparse.ArgumentParser()
    home=Path.home();ap.add_argument('--source',type=Path,default=Path('/mnt/data/stock'))
    ap.add_argument('--master',type=Path,default=home/'stock_analysis/step08g_final/step08g4_master_universe.csv')
    ap.add_argument('--parser',type=Path,default=home/'step09a3_validate_html_extraction.py')
    ap.add_argument('--helper',type=Path,default=home/'step09b1_build_small_timeseries.py')
    ap.add_argument('--out-root',type=Path,default=home/'stock_analysis/full_volume_research')
    ap.add_argument('--run-name',default='baseline_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
    ap.add_argument('--start',default='2024-03-27');ap.add_argument('--end',default='2026-09-02')
    ap.add_argument('--max-dates',type=int,default=0,help='Optional test subset; 0 means all')
    ap.add_argument('--max-codes',type=int,default=0,help='Optional test subset; 0 means all')
    ap.add_argument('--lookback',type=int,default=20);ap.add_argument('--min-coverage',type=float,default=.8)
    ap.add_argument('--bootstrap',type=int,default=500)
    args=ap.parse_args()
    for path in [args.source,args.master,args.parser,args.helper]:
        if not path.exists():ap.error('Missing input: '+str(path))
    if args.lookback<10 or not .2<=args.min_coverage<=1 or args.bootstrap<100:ap.error('Invalid parameter')
    helper=module(args.helper,'validated_step09b1');parser=module(args.parser,'validated_step09a3')
    codes,_,_,_=helper.read_master(args.master)
    master=pd.read_csv(args.master,dtype=str,encoding='utf-8-sig').fillna('')
    markets=dict(zip(master['code'],master['master_market']))
    codes=sorted(codes)
    if args.max_codes:codes=codes[:args.max_codes]
    dates=get_dates(args.source,args.start,args.end,args.max_dates)
    if not dates:ap.error('No collection dates found')
    run=args.out_root/args.run_name
    if run.exists() and (run/'event_return_summary.csv').exists():
        ap.error('This run already has finished outputs. Use a different --run-name.')
    run.mkdir(parents=True,exist_ok=True)
    settings=run/'settings.json'
    signature=dict(source=str(args.source),master=str(args.master),start=args.start,end=args.end,
                   max_dates=args.max_dates,max_codes=args.max_codes,lookback=args.lookback,min_coverage=args.min_coverage,
                   codes=len(codes),dates=[x.name for x in dates])
    if settings.exists():
        if json.loads(settings.read_text(encoding='utf-8'))!=signature:ap.error('Run settings changed; choose a new --run-name.')
    else:settings.write_text(json.dumps(signature,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'전체 분석 시작: 종목 {len(codes):,}개 / 날짜 폴더 {len(dates):,}개. 중단 시 동일 명령 재실행 가능.',flush=True)
    audit=extract(args,run,dates,set(codes),parser,helper)
    analyze(args,run,audit,dates,codes,markets)

if __name__=='__main__':main()
