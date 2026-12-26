#!/usr/bin/env python3
"""Event-first interim dashboard; read-only on all inputs; new unique output folder."""
import argparse,base64,io,json,html
from pathlib import Path
from datetime import datetime
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path.home()/'stock_analysis/interim_reports'
def fig64(fig):
 b=io.BytesIO();fig.savefig(b,format='png',dpi=125,bbox_inches='tight',facecolor='white');plt.close(fig)
 return base64.b64encode(b.getvalue()).decode('ascii')
def main():
 ap=argparse.ArgumentParser(description='Create searchable event-first interim HTML from existing interim CSV files.')
 ap.add_argument('--interim-dir',type=Path,default=None,help='Folder containing provisional_volume_spikes.csv')
 ap.add_argument('--shards',type=Path,default=Path.home()/'stock_analysis/full_volume_research/full_baseline_20261115/daily_shards')
 ap.add_argument('--out-root',type=Path,default=ROOT)
 args=ap.parse_args()
 source=args.interim_dir
 if source is None:
  candidates=sorted(ROOT.glob('interim_*/provisional_volume_spikes.csv'),key=lambda p:p.stat().st_mtime,reverse=True)
  if not candidates:ap.error('No interim CSV found; pass --interim-dir')
  source=candidates[0].parent
 events_path=source/'provisional_volume_spikes.csv'
 if not events_path.exists():ap.error('Missing '+str(events_path))
 ev=pd.read_csv(events_path,dtype={'code':str,'collection_date':str},low_memory=False)
 if not {'code','collection_date','volume_ratio'}.issubset(ev.columns):ap.error('Unexpected event CSV columns')
 ev['code']=ev.code.astype(str).str.zfill(6)
 ev['collection_date']=ev.collection_date.astype(str)
 ev['volume_ratio']=pd.to_numeric(ev.volume_ratio,errors='coerce')
 needed=set(ev.code.unique());lookup={}
 # Source CSV shards are never modified. Stop when all event codes have names.
 for f in sorted(args.shards.glob('*.csv')):
  if len(lookup)==len(needed):break
  if not f.with_suffix('.json').exists():continue
  try:
   x=pd.read_csv(f,usecols=['code','name','market'],dtype=str,low_memory=False)
   for code,name,market in x[['code','name','market']].itertuples(index=False,name=None):
    code=str(code).zfill(6)
    if code in needed and code not in lookup and pd.notna(name):lookup[code]=(str(name),str(market) if pd.notna(market) else '미확인')
  except (OSError,ValueError):continue
 ev['name']=ev.code.map(lambda c:lookup.get(c,('미확인',''))[0]);ev['market']=ev.code.map(lambda c:lookup.get(c,('','미확인'))[1])
 ev=ev.sort_values(['collection_date','volume_ratio'],ascending=[True,False])
 quality_path=source/'daily_collection_quality.csv'
 quality=pd.read_csv(quality_path,dtype={'date':str}) if quality_path.exists() else pd.DataFrame()
 bydate=ev.groupby('collection_date').agg(events=('code','size'),stocks=('code','nunique'),max_ratio=('volume_ratio','max')).reset_index().rename(columns={'collection_date':'date'})
 if not quality.empty:
  bydate=quality.merge(bydate,on='date',how='left');bydate[['events','stocks']]=bydate[['events','stocks']].fillna(0).astype(int)
  bydate['max_ratio']=bydate.max_ratio.fillna(0)
 else:bydate['valid_rows']=np.nan
 bydate['events_per_100_valid']=np.where(bydate.valid_rows.gt(0),bydate.events/bydate.valid_rows*100,np.nan)
 summary_path=source/'provisional_event_returns.csv'
 summary=pd.read_csv(summary_path) if summary_path.exists() else pd.DataFrame()
 stamp=datetime.now().strftime('%Y%m%d_%H%M%S_%f');out=args.out_root/('event_dashboard_'+stamp);out.mkdir(parents=True,exist_ok=False)
 ev.to_csv(out/'all_volume_spike_events_named.csv',index=False,encoding='utf-8-sig')
 bydate.to_csv(out/'all_dates_event_counts.csv',index=False,encoding='utf-8-sig')
 if not summary.empty:summary.to_csv(out/'event_return_summary.csv',index=False,encoding='utf-8-sig')
 # Embedded charts; no external image dependencies.
 plt.rcParams['font.family']=['DejaVu Sans'];plt.rcParams['axes.unicode_minus']=False
 fig,ax=plt.subplots(figsize=(12,3.6));ax.plot(pd.to_datetime(bydate.date),bydate.events,lw=1.3);ax.set_title('Volume-spike events by collection date (>= 2x)');ax.set_ylabel('Events');ax.grid(alpha=.2);fig.autofmt_xdate();chart_date=fig64(fig)
 fig,ax=plt.subplots(figsize=(10,3.6));hist=ev.volume_ratio.clip(upper=20).dropna();ax.hist(hist,bins=36);ax.set_title('Event volume ratio distribution (20x+ capped)');ax.set_xlabel('Volume / prior 20-observation mean');ax.set_ylabel('Events');chart_hist=fig64(fig)
 chart_return=''
 if not summary.empty:
  fig,ax=plt.subplots(figsize=(10,3.6))
  for threshold,g in summary.groupby('threshold'):
   g=g.sort_values('horizon_days');ax.plot(g.horizon_days,g.mean_return_pct,marker='o',label=threshold)
  ax.axhline(0,color='gray',lw=.8);ax.set_xticks([1,3,5,10]);ax.set_title('Provisional mean forward returns');ax.set_xlabel('Forward observed days');ax.set_ylabel('Mean return (%)');ax.legend();ax.grid(alpha=.2);chart_return=fig64(fig)
 cols=['collection_date','name','code','market','volume_ratio','close','volume','return_1d_pct','return_3d_pct','return_5d_pct','return_10d_pct']
 for c in cols:
  if c not in ev:ev[c]=np.nan
 data=[]
 for row in ev[cols].itertuples(index=False,name=None):
  values=[]
  for j,v in enumerate(row):
   if pd.isna(v):values.append(None)
   elif j in [4,7,8,9,10]:values.append(round(float(v),3))
   elif j in [5,6]:values.append(round(float(v)))
   else:values.append(str(v))
  data.append(values)
 date_data=[]
 for row in bydate[['date','events','stocks','valid_rows','events_per_100_valid']].itertuples(index=False,name=None):
  date_data.append([None if pd.isna(v) else (round(float(v),3) if isinstance(v,(float,np.floating)) else v) for v in row])
 safe_json=lambda v:json.dumps(v,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
 html_text='''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>거래량 급증 이벤트 중심 중간보고서</title><style>
 :root{font-family:system-ui,'Malgun Gothic',sans-serif;color:#172337;background:#f5f7fb}body{max-width:1280px;margin:30px auto;padding:0 18px}h1{font-size:27px}h2{margin-top:38px}p{line-height:1.65}.muted{color:#64748b}.note{background:#fff7e5;border-left:4px solid #d59b30;padding:13px 17px;border-radius:5px}.stats{display:flex;gap:12px;flex-wrap:wrap}.tile{background:white;border:1px solid #e2e8f0;border-radius:12px;padding:16px 22px;min-width:165px}.tile b{display:block;font-size:24px}.panel{background:white;border:1px solid #e2e8f0;border-radius:12px;padding:18px;margin:16px 0}img{max-width:100%;height:auto}input,select{border:1px solid #cbd5e1;border-radius:7px;padding:9px;font:inherit;max-width:100%}.filters{display:flex;flex-wrap:wrap;gap:10px;align-items:center}.tablewrap{overflow:auto;max-height:640px}table{border-collapse:collapse;width:100%;font-size:13px;white-space:nowrap}th,td{padding:9px 12px;text-align:left;border-bottom:1px solid #e2e8f0}th{position:sticky;top:0;background:#eaf0f7;z-index:1}td.num{text-align:right;font-variant-numeric:tabular-nums}.positive{color:#b42318}.negative{color:#1769aa}button{border:1px solid #cbd5e1;background:white;padding:8px 13px;border-radius:7px;cursor:pointer}button:disabled{opacity:.35}.pager{display:flex;gap:12px;align-items:center;margin-top:12px}a{color:#1769aa}.help{font-size:13px;color:#64748b}
 </style></head><body><h1>거래량 급증 이벤트 중심 중간보고서</h1><p class="muted">스냅샷 원본: SOURCE_DATE · 생성: CREATED</p><div class="note"><b>잠정 탐색 결과</b> · 공식 거래일, 기업행동, 수정주가, 부분 수집일, 생존편향 검증 전입니다. 미래 수익률은 유효한 후속 관측치가 있을 때만 표시하며 인과관계나 투자 신호를 의미하지 않습니다. 급증 3배·5배는 2배 집합에 포함됩니다.</div>
 <div class="stats"><div class="tile">2배 이상 급증 사건<b>EVENTS</b></div><div class="tile">급증 발생 종목<b>STOCKS</b></div><div class="tile">관측된 날짜<b>DATES</b></div><div class="tile">종목명 확인<b>NAMES</b></div></div>
 <h2>1. 전체 기간 이벤트 발생 추이</h2><div class="panel"><img alt="날짜별 거래량 급증 건수" src="data:image/png;base64,CHART_DATE"></div>
 <h2>2. 급증 강도와 이후 수익률</h2><div class="panel"><img alt="거래량 급증 배율 분포" src="data:image/png;base64,CHART_HIST"></div>RETURN_CHART
 <h2>3. 이벤트 발생 날짜별 전체 목록</h2><p class="help">모든 수집 날짜를 표시합니다. 사건이 0건인 날짜도 포함합니다(품질 CSV에 있는 경우). 날짜를 클릭하면 아래 사건 목록이 필터링됩니다.</p><div class="panel"><div class="filters"><input id="dateSearch" type="search" placeholder="날짜 검색 (예: 2024-06)"><select id="dateSort"><option value="date">날짜순</option><option value="events">이벤트 많은 순</option><option value="rate">유효 관측치 대비 발생률순</option></select><button id="dateClear">날짜 필터 해제</button></div><p id="dateCount" class="help"></p><div class="tablewrap"><table><thead><tr><th>날짜</th><th>급증 사건</th><th>급증 종목</th><th>유효 거래 관측</th><th>100관측당 사건</th></tr></thead><tbody id="dateBody"></tbody></table></div><div class="pager"><button id="datePrev">이전</button><span id="datePage"></span><button id="dateNext">다음</button></div></div>
 <h2>4. 모든 거래량 급증 사건 검색</h2><p class="help">종목명·코드·날짜·시장·급증 배율을 조합해 검색할 수 있습니다. 전체 사건은 HTML 내부에 포함되어 있고, CSV로도 별도 저장했습니다.</p><div class="panel"><div class="filters"><input id="q" type="search" placeholder="종목명 또는 종목코드"><input id="selectedDate" type="search" placeholder="날짜 (YYYY-MM-DD 또는 YYYY-MM)"><select id="market"><option value="">전체 시장</option><option value="코스피">코스피</option><option value="코스닥">코스닥</option></select><select id="ratio"><option value="2">2배 이상</option><option value="3">3배 이상</option><option value="5">5배 이상</option><option value="10">10배 이상</option></select><button id="reset">초기화</button></div><p id="eventCount" class="help"></p><div class="tablewrap"><table><thead><tr><th>날짜</th><th>종목명</th><th>코드</th><th>시장</th><th>급증 배율</th><th>종가</th><th>거래량</th><th>1일 후 %</th><th>3일 후 %</th><th>5일 후 %</th><th>10일 후 %</th></tr></thead><tbody id="eventBody"></tbody></table></div><div class="pager"><button id="eventPrev">이전</button><span id="eventPage"></span><button id="eventNext">다음</button></div></div>
 <h2>5. 해석 및 파일 안내</h2><p>이 보고서의 사건 정의는 이전 20개 유효 관측치 평균 대비 당일 거래량 2배 이상입니다. 날짜별 급증 건수는 전체 시장의 절대 건수이며, 관측 종목 수가 달라질 수 있어 비율도 함께 제시했습니다. 데이터가 존재하지 않는 날과 실제 휴장일은 아직 공식적으로 분리하지 않았습니다.</p><p>함께 생성되는 <code>all_volume_spike_events_named.csv</code>는 모든 사건과 종목명, <code>all_dates_event_counts.csv</code>는 모든 날짜별 건수, <code>event_return_summary.csv</code>는 요약 통계입니다. 입력 CSV와 서버 원본은 읽기 전용으로 사용했습니다.</p>
 <script>const E=EVENT_JSON,D=DATE_JSON;let ef=[],df=[],ep=0,dp=0;const pageSize=50,$=id=>document.getElementById(id);function esc(x){return String(x??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}function num(v,d=0){return v===null||v===undefined?'—':Number(v).toLocaleString('ko-KR',{minimumFractionDigits:d,maximumFractionDigits:d})}function ret(v){return v===null?'—':`<span class="${v>0?'positive':v<0?'negative':''}">${v>0?'+':''}${num(v,2)}</span>`}function renderEvents(){let slice=ef.slice(ep*pageSize,(ep+1)*pageSize);$('eventBody').innerHTML=slice.map(r=>`<tr><td>${esc(r[0])}</td><td>${esc(r[1])}</td><td>${esc(r[2])}</td><td>${esc(r[3])}</td><td class="num">${num(r[4],2)}×</td><td class="num">${num(r[5])}</td><td class="num">${num(r[6])}</td>${[7,8,9,10].map(i=>`<td class="num">${ret(r[i])}</td>`).join('')}</tr>`).join('');$('eventCount').textContent=`조건에 맞는 사건 ${num(ef.length)}건 / 전체 ${num(E.length)}건`;$('eventPage').textContent=`${ep+1} / ${Math.max(1,Math.ceil(ef.length/pageSize))} 페이지`;$('eventPrev').disabled=ep===0;$('eventNext').disabled=(ep+1)*pageSize>=ef.length;}function filterEvents(){const q=$('q').value.trim().toLowerCase(),dt=$('selectedDate').value.trim(),m=$('market').value,ratio=Number($('ratio').value);ef=E.filter(r=>(!q||(r[1]+' '+r[2]).toLowerCase().includes(q))&&(!dt||r[0].includes(dt))&&(!m||r[3]===m)&&r[4]>=ratio);ep=0;renderEvents()}function renderDates(){let slice=df.slice(dp*pageSize,(dp+1)*pageSize);$('dateBody').innerHTML=slice.map(r=>`<tr><td><button data-date="${esc(r[0])}">${esc(r[0])}</button></td><td class="num">${num(r[1])}</td><td class="num">${num(r[2])}</td><td class="num">${num(r[3])}</td><td class="num">${num(r[4],2)}</td></tr>`).join('');$('dateCount').textContent=`날짜 ${num(df.length)}개`;$('datePage').textContent=`${dp+1} / ${Math.max(1,Math.ceil(df.length/pageSize))} 페이지`;$('datePrev').disabled=dp===0;$('dateNext').disabled=(dp+1)*pageSize>=df.length;}function filterDates(){const q=$('dateSearch').value.trim(),sort=$('dateSort').value;df=D.filter(r=>r[0].includes(q));if(sort==='events')df.sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]));else if(sort==='rate')df.sort((a,b)=>(b[4]??-1)-(a[4]??-1)||a[0].localeCompare(b[0]));else df.sort((a,b)=>a[0].localeCompare(b[0]));dp=0;renderDates()}for(const id of ['q','selectedDate','market','ratio'])$(id).addEventListener('input',filterEvents);for(const id of ['dateSearch','dateSort'])$(id).addEventListener('input',filterDates);$('reset').onclick=()=>{$('q').value='';$('selectedDate').value='';$('market').value='';$('ratio').value='2';filterEvents()};$('dateClear').onclick=()=>{$('selectedDate').value='';filterEvents()};$('dateBody').onclick=e=>{const b=e.target.closest('button[data-date]');if(!b)return;$('selectedDate').value=b.dataset.date;filterEvents();$('selectedDate').scrollIntoView({behavior:'smooth',block:'center'})};$('eventPrev').onclick=()=>{ep--;renderEvents()};$('eventNext').onclick=()=>{ep++;renderEvents()};$('datePrev').onclick=()=>{dp--;renderDates()};$('dateNext').onclick=()=>{dp++;renderDates()};filterDates();filterEvents();</script></body></html>'''
 replacements={'SOURCE_DATE':html.escape(source.name),'CREATED':datetime.now().strftime('%Y-%m-%d %H:%M'),'EVENTS':f'{len(ev):,}','STOCKS':f'{ev.code.nunique():,}','DATES':f'{len(bydate):,}','NAMES':f'{sum(ev.name.ne("미확인")):,} / {len(ev):,}','CHART_DATE':chart_date,'CHART_HIST':chart_hist,'RETURN_CHART':('<div class="panel"><img alt="이후 평균 수익률" src="data:image/png;base64,'+chart_return+'"></div>') if chart_return else '', 'EVENT_JSON':safe_json(data),'DATE_JSON':safe_json(date_data)}
 for k,v in replacements.items():html_text=html_text.replace(k,v)
 path=out/'event_focused_report.html';path.write_text(html_text,encoding='utf-8')
 print('완료 | 사건:',len(ev),'| 날짜:',len(bydate),'| 종목:',ev.code.nunique(),'| 종목명 확인:',sum(ev.name.ne('미확인')))
 print('HTML:',path);print('CSV:',out/'all_volume_spike_events_named.csv');print('결과 폴더:',out)
if __name__=='__main__':main()
