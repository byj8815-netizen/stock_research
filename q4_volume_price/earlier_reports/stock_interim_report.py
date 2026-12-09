#!/usr/bin/env python3
"""Read-only snapshot report of completed daily shards from full volume research."""
import argparse, json, html, csv
from pathlib import Path
from datetime import datetime
from collections import Counter, defaultdict
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

BASE=Path.home()/'stock_analysis/full_volume_research/full_baseline_20261115'
FIELDS=['date','total_files','selected_rows','valid_rows','zero_volume_rows','stale_rows','parse_errors','other_rows']
def save_csv(path,rows,columns):
    pd.DataFrame(rows,columns=columns).to_csv(path,index=False,encoding='utf-8-sig')
def main():
    ap=argparse.ArgumentParser(description='Generate an interim report from completed CSV+JSON shards; never changes running job.')
    ap.add_argument('--run-dir',type=Path,default=BASE)
    ap.add_argument('--out-root',type=Path,default=Path.home()/'stock_analysis/interim_reports')
    ap.add_argument('--lookback',type=int,default=20)
    args=ap.parse_args()
    shards=args.run_dir/'daily_shards'
    if not shards.is_dir():ap.error('daily_shards not found: '+str(shards))
    pairs=sorted(p for p in shards.glob('*.csv') if p.with_suffix('.json').exists())
    if not pairs:ap.error('No completed shard pairs')
    stamp=datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    out=args.out_root/('interim_'+stamp);out.mkdir(parents=True,exist_ok=False)
    daily=[];all_parts=[]; failures=[]
    for p in pairs:
        try:
            meta=json.loads(p.with_suffix('.json').read_text(encoding='utf-8'))
            # Snapshot read: concurrent writer creates files with CSV first and JSON last;
            # avoid a half-written shard by accepting only matching metadata row counts.
            df=pd.read_csv(p,dtype={'code':str,'collection_date':str,'trading_date':str},encoding='utf-8-sig',low_memory=False)
            if len(df)!=int(meta['rows']):raise ValueError('row count differs from metadata')
            for c in ['close','volume']:df[c]=pd.to_numeric(df[c],errors='coerce')
            df['code']=df['code'].astype(str).str.upper().str.zfill(6)
            df['collection_date']=df['collection_date'].astype(str)
            df['trading_date']=df['trading_date'].astype(str)
            counts=df['status'].value_counts().to_dict()
            daily.append(dict(date=p.stem,total_files=int(meta['files']),selected_rows=len(df),
                valid_rows=int(counts.get('TRADED_VALID',0)),zero_volume_rows=int(counts.get('ZERO_VOLUME_NO_TRADE',0)),
                stale_rows=int(counts.get('STALE_COLLECTION_EXCLUDED',0)),parse_errors=int(counts.get('PARSE_ERROR',0)),
                other_rows=int(len(df)-sum(counts.get(k,0) for k in ['TRADED_VALID','ZERO_VOLUME_NO_TRADE','STALE_COLLECTION_EXCLUDED','PARSE_ERROR']))))
            all_parts.append(df[['collection_date','trading_date','code','name','market','close','volume','status']])
        except Exception as exc:failures.append((p.name,str(exc)))
    if not all_parts:ap.error('No readable complete shards')
    daily=pd.DataFrame(daily).sort_values('date');data=pd.concat(all_parts,ignore_index=True)
    save_csv(out/'daily_collection_quality.csv',daily.to_dict('records'),FIELDS)
    dates=sorted(daily.date.tolist()); codes=sorted(data.code.unique()); n_dates=len(dates)
    market=data.groupby('market',dropna=False).agg(rows=('code','size'),stocks=('code','nunique'),valid=('status',lambda s:int(s.eq('TRADED_VALID').sum()))).reset_index()
    market.to_csv(out/'market_coverage.csv',index=False,encoding='utf-8-sig')
    # Expected dates are collection folders only, NOT an exchange-verified trading calendar.
    # A missing code on a collection date is not automatically a collection failure:
    # prelisting, delisting and temporary market status are unknown.
    obs=data.groupby('code').agg(name=('name','first'),market=('market','first'),observed_days=('collection_date','nunique'),
        valid_days=('status',lambda s:int(s.eq('TRADED_VALID').sum())),first_seen=('collection_date','min'),last_seen=('collection_date','max'),
        zero_volume=('status',lambda s:int(s.eq('ZERO_VOLUME_NO_TRADE').sum())),parse_errors=('status',lambda s:int(s.eq('PARSE_ERROR').sum()))).reset_index()
    obs['unobserved_folder_days']=n_dates-obs.observed_days
    obs['valid_ratio_of_observed_pct']=(obs.valid_days/obs.observed_days*100).round(2)
    obs.to_csv(out/'stock_coverage.csv',index=False,encoding='utf-8-sig')
    statuses=data.status.fillna('MISSING_STATUS').value_counts().rename_axis('status').reset_index(name='rows')
    statuses.to_csv(out/'status_counts.csv',index=False,encoding='utf-8-sig')
    # Conservative event preview: only valid, same-date quotes and consecutive snapshot
    # collection folders with complete 20-row history; a missing row breaks eligibility.
    # This is a provisional preview, not final study (calendar/corporate actions not verified).
    valid=data[(data.status=='TRADED_VALID')&(data.collection_date==data.trading_date)&data.close.gt(0)&data.volume.gt(0)].copy()
    valid=valid.drop_duplicates(['code','collection_date'],keep=False)
    calendar=pd.Index(dates)
    idx=pd.MultiIndex.from_product([codes,dates],names=['code','collection_date'])
    panel=valid.set_index(['code','collection_date'])[['close','volume']].reindex(idx)
    # Reindexing all collection dates includes holidays, so consecutive history is stricter
    # than final method. Remove days with >=90% stale observations before event preview.
    stale_share=data.groupby('collection_date').status.apply(lambda x:x.eq('STALE_COLLECTION_EXCLUDED').mean())
    skip_dates=set(stale_share[stale_share>=.9].index)
    usable_dates=[d for d in dates if d not in skip_dates]
    panel=panel.loc[pd.IndexSlice[:,usable_dates],:].reset_index().sort_values(['code','collection_date'])
    g=panel.groupby('code',sort=False)
    prior=g.volume.shift(1)
    prior_mean=prior.groupby(panel.code).transform(lambda s:s.rolling(args.lookback,min_periods=args.lookback).mean())
    prior_count=prior.notna().groupby(panel.code).transform(lambda s:s.rolling(args.lookback,min_periods=args.lookback).sum())
    eligible=panel.volume.gt(0)&panel.close.gt(0)&prior_count.eq(args.lookback)&prior_mean.gt(0)
    panel['volume_ratio']=panel.volume/prior_mean
    event=panel.loc[eligible&panel.volume_ratio.ge(2),['code','collection_date','close','volume','volume_ratio']].copy()
    for h in [1,3,5,10]:
        fut=g.close.shift(-h)
        valid_window=pd.Series(True,index=panel.index)
        for k in range(1,h+1):valid_window &= g.close.shift(-k).gt(0)&g.volume.shift(-k).gt(0)
        panel[f'return_{h}d_pct']=((fut/panel.close)-1).mul(100).where(valid_window)
        event=event.merge(panel[['code','collection_date',f'return_{h}d_pct']],on=['code','collection_date'],how='left')
    event=event.sort_values('volume_ratio',ascending=False)
    event.to_csv(out/'provisional_volume_spikes.csv',index=False,encoding='utf-8-sig')
    summaries=[]
    for t in [2,3,5]:
        sub=event[event.volume_ratio>=t]
        for h in [1,3,5,10]:
            x=sub[f'return_{h}d_pct'].dropna()
            summaries.append(dict(threshold=f'{t}x',horizon_days=h,events=len(sub),valid_returns=len(x),
                mean_return_pct=round(float(x.mean()),4) if len(x) else np.nan,
                median_return_pct=round(float(x.median()),4) if len(x) else np.nan,
                positive_pct=round(float((x>0).mean()*100),2) if len(x) else np.nan))
    sm=pd.DataFrame(summaries);sm.to_csv(out/'provisional_event_returns.csv',index=False,encoding='utf-8-sig')
    plt.figure(figsize=(11,4));plt.plot(pd.to_datetime(daily.date),daily.valid_rows,linewidth=1.5);plt.xticks(rotation=25);plt.title('Valid stock observations by collection date');plt.ylabel('Rows');plt.tight_layout();plt.savefig(out/'valid_rows_by_date.png',dpi=150);plt.close()
    plt.figure(figsize=(8,4));plt.bar(statuses.status.astype(str),statuses.rows);plt.xticks(rotation=35,ha='right');plt.title('Extraction status distribution');plt.tight_layout();plt.savefig(out/'status_distribution.png',dpi=150);plt.close()
    if len(event):
        plt.figure(figsize=(8,4));plt.hist(np.clip(event.volume_ratio.to_numpy(),2,20),bins=24);plt.xlabel('Volume ratio (clipped at 20x)');plt.ylabel('Events');plt.title('Provisional volume spike distribution');plt.tight_layout();plt.savefig(out/'spike_ratio_distribution.png',dpi=150);plt.close()
    stats={'snapshot_date':datetime.now().isoformat(timespec='seconds'),'run_dir':str(args.run_dir),'completed_shards':n_dates,
        'planned_folders':len(json.loads((args.run_dir/'settings.json').read_text(encoding='utf-8')).get('dates',[])) if (args.run_dir/'settings.json').exists() else None,
        'rows':len(data),'observed_stocks':len(codes),'valid_rows':int(data.status.eq('TRADED_VALID').sum()),
        'parse_errors':int(data.status.eq('PARSE_ERROR').sum()),'zero_volume_rows':int(data.status.eq('ZERO_VOLUME_NO_TRADE').sum()),
        'stale_rows':int(data.status.eq('STALE_COLLECTION_EXCLUDED').sum()),'event_count_2x':len(event),
        'unreadable_shards':failures,'provisional_skipped_stale_dates':len(skip_dates)}
    (out/'snapshot_summary.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2),encoding='utf-8')
    def esc(x):return html.escape(str(x))
    def table(frame,limit=20):
        if frame.empty:return '<p>해당 데이터 없음</p>'
        return frame.head(limit).to_html(index=False,border=0,classes='data',escape=True,na_rep='—')
    progress=(n_dates/stats['planned_folders']*100) if stats['planned_folders'] else 0
    chartimgs=['valid_rows_by_date.png','status_distribution.png']+(['spike_ratio_distribution.png'] if len(event) else [])
    imgs=''.join(f'<figure><img src="{x}" alt="{x}"><figcaption>{esc(x)}</figcaption></figure>' for x in chartimgs)
    text=f'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>거래량-주가 연구 중간보고서</title><style>
    body{{font-family:system-ui,'Malgun Gothic',sans-serif;max-width:1100px;margin:30px auto;padding:0 20px;color:#1c2936;line-height:1.6;background:#fafbfd}}
    h1{{font-size:28px}}h2{{margin-top:36px;border-bottom:2px solid #e3eaf2;padding-bottom:6px}}.muted{{color:#64748b}}.stats{{display:flex;flex-wrap:wrap;gap:12px}}
    .tile{{background:white;border:1px solid #e2e8f0;border-radius:12px;padding:15px 18px;min-width:140px}}.tile b{{display:block;font-size:24px}}
    .warn{{border-left:4px solid #d39a30;background:#fff9e9;padding:12px 18px}}table.data{{border-collapse:collapse;background:white;font-size:13px;width:100%;overflow-wrap:anywhere}}
    .data td,.data th{{border-bottom:1px solid #e3eaf2;padding:7px;text-align:left}}.data th{{background:#eef3f8}}figure{{margin:20px 0}}img{{max-width:100%;height:auto;border:1px solid #e3eaf2;background:white}}figcaption{{font-size:12px;color:#64748b}}
    </style></head><body><h1>거래량과 주가의 선후관계 — 중간보고서</h1><p class="muted">스냅샷: {esc(stats['snapshot_date'])} | 원본과 진행 중인 분석 파일은 수정하지 않음</p>
    <div class="warn"><b>중간 결과 · 최종 결론 아님</b><p>분석 중 저장 완료된 날짜별 파일만 사용했습니다. 수집 폴더는 거래소 공식 거래일 달력이 아니며, 수정주가·기업행동·상장폐지·생존편향이 검증되지 않았습니다. 거래량 급증과 미래 수익률 수치는 잠정적이며 인과관계를 뜻하지 않습니다.</p></div>
    <h2>1. 추출 진행 상황</h2><div class="stats"><div class="tile">완료된 날짜 파일<b>{n_dates:,}</b>/{esc(stats['planned_folders'] or '?')} ({progress:.1f}%)</div><div class="tile">추출 관측치<b>{len(data):,}</b></div><div class="tile">관측된 종목<b>{len(codes):,}</b></div><div class="tile">유효 거래 관측치<b>{stats['valid_rows']:,}</b></div></div>
    <p>유효 거래 관측치 비율: {stats['valid_rows']/len(data)*100:.2f}%. CSV와 JSON 메타데이터가 함께 존재하고 행 수가 일치하는 파일만 스냅샷에 포함했습니다.</p>
    <h2>2. 수집 품질 및 결측</h2><p>파싱 오류 {stats['parse_errors']:,}건, 거래량 0 판정 {stats['zero_volume_rows']:,}건, 이전 시세 판정 {stats['stale_rows']:,}건.</p>
    <p>종목별 <code>unobserved_folder_days</code>는 전체 수집 폴더에서 해당 종목이 보이지 않은 날짜 수이며, 실제 결측치로 확정한 수치는 아닙니다. 신규상장 전·상장폐지 후·휴장일·부분 수집일을 아직 구분하지 못했습니다.</p>
    {imgs}<h3>상태별 건수</h3>{table(statuses,30)}<h3>날짜별 품질 (최근 15개)</h3>{table(daily.tail(15),15)}
    <h2>3. 시장별 관측 현황</h2>{table(market,30)}
    <h2>4. 종목별 데이터 커버리지</h2><p>아래는 관측된 날짜 수가 가장 적은 종목 20개입니다. 상장기간 미확인 상태이므로 수집 결측으로 단정하지 않습니다.</p>{table(obs.sort_values(['observed_days','code']).head(20),20)}
    <h2>5. 거래량 급증 잠정 결과</h2><p>현재 스냅샷에 포함된 종목별 과거 20개 유효 거래 관측치가 모두 있는 경우만 사용했습니다. 거래량 급증은 당일 거래량 / 이전 20개 관측치 평균 거래량이 2배 이상인 사건입니다. 3배·5배 기준은 중첩됩니다. 추출 폴더의 비거래일·부분 수집일이 완전히 검증되지 않았으므로 엄격한 최종 사건 정의와 차이가 있을 수 있습니다.</p>
    <p>2배 이상 잠정 사건: <b>{len(event):,}건</b>. 사건 이후 1·3·5·10일 수익률은 해당 스냅샷에서 충분한 미래 관측치가 있고 중간 거래 자료가 유효한 경우에만 계산했습니다.</p>
    {table(sm,20)}<h3>거래량 급증 상위 사례</h3>{table(event.head(20).round(3),20)}
    <h2>6. 해석 시 주의사항과 다음 단계</h2><p>이 중간보고서는 현재 확보된 날짜에만 기반합니다. 최종 연구에서는 날짜별 수집량에 따른 부분 수집 제외, 휴장일 검증, 가격 불연속 점검, 종목 유형·상장기간 검증, 시장별 구분 및 종목 단위 부트스트랩 추론이 필요합니다. 일부 결과는 최종 연구 결과와 달라질 수 있습니다.</p>
    <p>원본 HTML은 읽지 않았으며, 진행 중인 <code>daily_shards</code> 파일도 수정하지 않았습니다. CSV/PNG/HTML은 이 보고서 전용 새 폴더에만 생성했습니다.</p></body></html>'''
    (out/'interim_report.html').write_text(text,encoding='utf-8')
    print(f'중간보고서 생성 완료 | 날짜 {n_dates}/{stats["planned_folders"]} | 관측치 {len(data):,} | 2배 급증 후보 {len(event):,}')
    print('HTML:',out/'interim_report.html')
    print('결과 폴더:',out)
    if failures:print('읽기 실패 파일:',failures[:5])
if __name__=='__main__':main()
