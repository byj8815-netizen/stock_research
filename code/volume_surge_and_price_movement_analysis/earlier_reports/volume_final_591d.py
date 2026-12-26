#!/usr/bin/env python3
"""Create a self-contained interactive volume-definition report from existing daily_shards.
Never writes into /mnt/data/stock or modifies the baseline run. Python: pandas, numpy.
"""
import argparse, json, gzip, base64, re
from pathlib import Path
import numpy as np
import pandas as pd

HTML=r'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>거래량 급증 정의별 종목 분석</title><style>
:root{font-family:system-ui,'Malgun Gothic',sans-serif;color:#18283c;background:#f4f7fb}body{max-width:1320px;margin:25px auto;padding:0 16px}h1{font-size:26px}h2{margin-top:30px}.muted{color:#607188}.panel{background:white;border:1px solid #dbe4f0;border-radius:12px;padding:18px;margin:14px 0}.controls{display:flex;gap:12px;flex-wrap:wrap;align-items:end}label{display:flex;flex-direction:column;gap:5px;font-size:13px;color:#42546a}select,input{padding:9px;border:1px solid #bfcfe1;border-radius:7px;font:inherit;background:white}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}.card{background:#f5f8fc;border-radius:9px;padding:12px}.card b{font-size:22px;display:block;margin-top:5px}.tablewrap{overflow:auto;max-height:620px}table{border-collapse:collapse;width:100%;white-space:nowrap;font-size:13px}th,td{padding:8px 11px;text-align:left;border-bottom:1px solid #e4ebf3}th{position:sticky;top:0;background:#eaf0f8}td.num{text-align:right}button{border:1px solid #bdcee1;border-radius:6px;padding:8px 12px;background:white;cursor:pointer}.warn{background:#fff7e8;border-left:4px solid #c79023;padding:12px}.graph{width:100%;height:290px}.mini{font-size:12px;color:#5e7188}.good{color:#a51f27}.bad{color:#1763a4}#archive{margin-top:45px;border-top:3px solid #a7b6ca;padding-top:20px}#archive iframe{width:100%;height:850px;border:1px solid #ccd8e7;border-radius:8px}
</style></head><body><h1>거래량 급증 정의 실험실 · 업종별·종목별 동적 분석</h1><p class="muted">기존 연구의 날짜·종목별 데이터에서 급증 조건을 새로 판정하고 모든 통계와 목록을 재계산합니다. CSV 수동 입력은 필요하지 않습니다.</p><div class="warn">분석용 관측 자료이며 투자 성과를 보장하지 않습니다. 종가 수익률은 수정주가·거래비용·시장 조정 미반영. 원본 수집 범위·부분 수집일·생존편향의 한계가 있습니다. 기존 보고서가 첨부된 경우 하단에 <b>고정 스냅샷</b>으로 보존됩니다.</div>
<div class="panel"><h2 style="margin-top:0">1. 거래량 급증 정의</h2><div class="controls"><label>기준<select id="method"><option value="prev">전일 거래량 대비</option><option value="mean7">직전 7거래일 평균 대비</option><option value="mean20" selected>직전 20거래일 평균 대비 (기존 연구)</option><option value="mean60">직전 60거래일 평균 대비</option><option value="median20">직전 20거래일 중앙값 대비</option></select></label><label>급증 배율<input id="multiple" type="number" value="2" min="0.1" step="0.1" style="width:90px"></label><label>시장<select id="market"><option value="">전체</option><option value="KOSPI">코스피</option><option value="KOSDAQ">코스닥</option></select></label><label>업종<select id="sector"><option value="">전체 업종</option></select></label><label>종목명 또는 코드<input id="stock" placeholder="예: 삼성전자, 005930"></label><label>시작일<input type="date" id="from"></label><label>종료일<input type="date" id="to"></label><label>수익률 관측 기간<select id="horizon"><option value="1">1거래일</option><option value="3">3거래일</option><option value="5" selected>5거래일</option><option value="10">10거래일</option><option value="20">20거래일</option></select></label><button id="reset">초기화</button></div><p class="mini" id="definition"></p></div>
<div class="panel"><h2 style="margin-top:0">2. 조건별 분석 결과</h2><div class="cards" id="cards"></div><p class="mini" id="coverage"></p><h3>선택 조건의 미래 수익률 비교</h3><svg id="chart" class="graph" viewBox="0 0 900 290" role="img" aria-label="미래 수익률 그래프"></svg><div class="tablewrap"><table><thead><tr><th>수익률 기간</th><th>유효 사건</th><th>평균 수익률</th><th>중앙값</th><th>상승 확률</th></tr></thead><tbody id="horizons"></tbody></table></div></div>
<div class="panel"><h2 style="margin-top:0">3. 날짜별 급증 종목 수</h2><svg id="dateChart" class="graph" viewBox="0 0 900 290" role="img" aria-label="날짜별 급증 사건 수"></svg></div>
<div class="panel"><h2 style="margin-top:0">4. 급증 사건 전체 목록</h2><p class="mini">종목 검색, 날짜, 시장, 급증 정의에 따라 아래 목록과 수익률이 모두 바뀝니다. 최대 100개씩 표시합니다.</p><p id="count"></p><div class="tablewrap"><table><thead><tr><th>날짜</th><th>종목코드</th><th>종목명</th><th>시장</th><th>거래량</th><th>선택 기준 배율</th><th>1일</th><th>3일</th><th>5일</th><th>10일</th><th>20일</th><th>업종</th></tr></thead><tbody id="events"></tbody></table></div><p><button id="prevPage">이전</button> <span id="page"></span> <button id="nextPage">다음</button></p></div>
<div class="panel"><h2 style="margin-top:0">5. 분석 기준과 주의사항</h2><p>각 기준의 평균·중앙값은 당일을 제외한 직전 N개 <b>연속 유효 거래 관측일</b>로 계산합니다. 기준일 및 과거 구간은 유효 거래량이 양수이고 동일 수집 연속구간이며, 가격 불연속 판정이 없어야 합니다. 미래 수익률은 그 이후의 모든 관측일이 유효할 때만 계산합니다. 20거래일 후도 동일한 조건을 적용합니다. 부분 수집일은 구간을 끊고, 이전 시세만 수집된 휴장 추정일은 분석 달력에서 제외합니다.</p><p>이 보고서는 사건 정의별 기술통계 비교를 제공하며, 통계적 유의성·사건 중복·시장 및 업종 통제는 별도 검증이 필요합니다. 60일 기준은 60일의 완전한 이력이 필요하므로 사건 수가 적어질 수 있습니다.</p></div>
<div id="archive">__ARCHIVE__</div>
<script>const PACK="__PACK__";const META=__META__;let rows=[],matched=[],page=0;const $=id=>document.getElementById(id);const F=(x,n=2)=>Number.isFinite(x)?x.toLocaleString('ko-KR',{maximumFractionDigits:n,minimumFractionDigits:n}):'—';const P=x=>Number.isFinite(x)?(x>0?'+':'')+F(x*100)+'%':'—';const E=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function summarize(data,h){const v=data.map(r=>r[10+h]).filter(Number.isFinite).sort((a,b)=>a-b);if(!v.length)return {n:0,mean:NaN,median:NaN,pos:NaN};let sum=0,pos=0;for(const x of v){sum+=x;if(x>0)pos++}return {n:v.length,mean:sum/v.length,median:v.length%2?v[(v.length-1)/2]:(v[v.length/2-1]+v[v.length/2])/2,pos:pos/v.length}}
function draw(svgId,values,labels,isPct){const svg=$(svgId);svg.innerHTML='';const W=900,H=290,l=65,r=25,t=22,b=56,ww=W-l-r,hh=H-t-b;const nums=values.filter(Number.isFinite);if(!nums.length){svg.innerHTML='<text x="40" y="100">조건에 맞는 데이터가 없습니다.</text>';return}let lo=Math.min(0,...nums),hi=Math.max(0,...nums);if(hi===lo){hi+=1;lo-=1}const y=v=>t+(hi-v)/(hi-lo)*hh;const ns='http://www.w3.org/2000/svg';const add=(tag,attrs,txt)=>{let el=document.createElementNS(ns,tag);Object.entries(attrs).forEach(([k,v])=>el.setAttribute(k,v));if(txt!==undefined)el.textContent=txt;svg.appendChild(el)};for(let j=0;j<=4;j++){let v=lo+(hi-lo)*j/4;add('line',{x1:l,y1:y(v),x2:W-r,y2:y(v),stroke:'#e0e8f2'});add('text',{x:5,y:y(v)+4,'font-size':12,fill:'#63758b'},isPct?F(v*100,1)+'%':F(v,0))}let bw=ww/values.length;values.forEach((v,i)=>{if(!Number.isFinite(v))return;const xx=l+i*bw+bw*.18,yy=y(Math.max(0,v)),bottom=y(Math.min(0,v));add('rect',{x:xx,y:yy,width:bw*.64,height:Math.max(1,bottom-yy),fill:v>=0?'#3b82b6':'#d27463',rx:2});if(values.length<=18)add('text',{x:xx+bw*.32,y:H-29,'text-anchor':'middle','font-size':12,fill:'#44546b'},labels[i]);});}
function update(){const method=$('method').value,threshold=Number($('multiple').value),market=$('market').value,stock=$('stock').value.trim().toLowerCase(),sector=$('sector').value,from=$('from').value,to=$('to').value,h=Number($('horizon').value);const idx={prev:5,mean7:6,mean20:7,mean60:8,median20:9}[method];$('definition').textContent=`당일 거래량 ÷ ${$('method').selectedOptions[0].textContent} ≥ ${threshold}배 · 과거 데이터가 부족한 종목/날짜는 제외`;matched=Number.isFinite(threshold)&&threshold>0?rows.filter(r=>r[idx]!=null&&r[idx]>=threshold&&(!market||r[3].includes(market))&&(!sector||r[15]===sector)&&(!stock||(r[1]+' '+r[2]).toLowerCase().includes(stock))&&(!from||r[0]>=from)&&(!to||r[0]<=to)):[];page=0;const stats=[1,3,5,10,20].map((x,i)=>summarize(matched,i));const chosen=stats[[1,3,5,10,20].indexOf(h)];const unique=new Set(matched.map(r=>r[1])).size;$('cards').innerHTML=[['급증 사건 수',F(matched.length,0)],['급증 종목 수',F(unique,0)],['수익률 유효 사건',F(chosen.n,0)],['평균 수익률',P(chosen.mean)],['중앙값 수익률',P(chosen.median)],['상승 확률',Number.isFinite(chosen.pos)?F(chosen.pos*100,1)+'%':'—']].map(([a,b])=>`<div class="card">${a}<b>${b}</b></div>`).join('');$('coverage').textContent=`선택한 ${h}거래일 후 수익률: ${F(chosen.n,0)}건 / 급증 사건 ${F(matched.length,0)}건 (미래 유효 관측이 부족한 사건은 수익률 계산에서 제외)`;$('horizons').innerHTML=stats.map((s,i)=>`<tr><td>${[1,3,5,10,20][i]}일</td><td>${F(s.n,0)}</td><td>${P(s.mean)}</td><td>${P(s.median)}</td><td>${Number.isFinite(s.pos)?F(s.pos*100,1)+'%':'—'}</td></tr>`).join('');draw('chart',stats.map(s=>s.mean),['1일','3일','5일','10일','20일'],true);const daily=new Map;matched.forEach(r=>daily.set(r[0],(daily.get(r[0])||0)+1));const keys=[...daily.keys()].sort();const compressed=keys.length>90;const by=compressed?Math.ceil(keys.length/80):1;let vals=[],labels=[];for(let i=0;i<keys.length;i+=by){vals.push(keys.slice(i,i+by).reduce((sum,k)=>sum+daily.get(k),0));labels.push(keys[i].slice(5))}draw('dateChart',vals,labels,false);renderPage()}
function renderPage(){const start=page*100,slice=matched.slice(start,start+100);$('count').textContent=`${F(matched.length,0)}건 중 ${F(start+1,0)}–${F(Math.min(start+100,matched.length),0)}건`;const idx={prev:5,mean7:6,mean20:7,mean60:8,median20:9}[$('method').value];$('events').innerHTML=slice.map(r=>`<tr><td>${r[0]}</td><td>${E(r[1])}</td><td>${E(r[2])}</td><td>${E(r[3])}</td><td class="num">${F(r[4],0)}</td><td class="num">${F(r[idx])}×</td>${[10,11,12,13,14].map(k=>`<td class="num">${P(r[k])}</td>`).join('')}<td>${E(r[15]||'미분류')}</td></tr>`).join('');$('page').textContent=`${page+1} / ${Math.max(1,Math.ceil(matched.length/100))}`;$('prevPage').disabled=page===0;$('nextPage').disabled=(page+1)*100>=matched.length}
$('prevPage').onclick=()=>{page--;renderPage()};$('nextPage').onclick=()=>{page++;renderPage()};$('reset').onclick=()=>{$('method').value='mean20';$('multiple').value='2';$('market').value='';$('sector').value='';$('stock').value='';$('from').value='';$('to').value='';$('horizon').value='5';update()};document.querySelectorAll('#method,#multiple,#market,#sector,#stock,#from,#to,#horizon').forEach(e=>e.addEventListener('input',update));
async function init(){try{const bin=Uint8Array.from(atob(PACK),c=>c.charCodeAt(0));const stream=new Blob([bin]).stream().pipeThrough(new DecompressionStream('gzip'));const text=await new Response(stream).text();rows=JSON.parse(text);const sectors=[...new Set(rows.map(r=>r[15]).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'ko'));$('sector').innerHTML='<option value="">전체 업종</option>'+sectors.map(s=>'<option value="'+E(s)+'">'+E(s)+'</option>').join('');$('coverage').textContent=`내장된 분석 대상 ${F(rows.length,0)}행 · 수집 날짜 ${META.dates}개`;update()}catch(err){$('coverage').textContent='내장 데이터 압축 해제 실패: '+err+' (최신 Chrome/Edge 권장)'}}init();
</script></body></html>'''

def build(args):
    run=args.run.expanduser().resolve(); shards=run/'daily_shards'
    if not shards.is_dir():raise SystemExit(f'일별 데이터 폴더가 없습니다: {shards}')
    paths=sorted(shards.glob('????-??-??.csv'))
    if len(paths)<22:raise SystemExit('데이터 날짜가 22개 미만입니다. 기존 분석 추출이 더 진행되어야 합니다.')
    print(f'일별 CSV {len(paths)}개 로드',flush=True)
    frames=[]; audit=[]
    for p in paths:
        f=pd.read_csv(p,dtype={'code':str},encoding='utf-8-sig',usecols=['collection_date','trading_date','code','name','market','close','volume','status'],low_memory=False)
        frames.append(f)
        meta=p.with_suffix('.json')
        if meta.exists():
            info=json.loads(meta.read_text(encoding='utf-8'));audit.append((p.stem,info.get('files',len(f))))
        else:audit.append((p.stem,len(f)))
    df=pd.concat(frames,ignore_index=True);del frames
    print(f'관측치 {len(df):,}행',flush=True)
    audit=pd.DataFrame(audit,columns=['date','files']).set_index('date')
    rolling=audit['files'].astype(float).rolling(11,center=True,min_periods=3).median()
    audit['partial']=audit['files']<rolling*args.min_coverage
    df['collection_date']=pd.to_datetime(df['collection_date']);df['trading_date']=pd.to_datetime(df['trading_date'],errors='coerce')
    df['close']=pd.to_numeric(df['close'],errors='coerce');df['volume']=pd.to_numeric(df['volume'],errors='coerce')
    stale=df.groupby(df['collection_date'].dt.strftime('%Y-%m-%d'))['status'].agg(lambda s:s.eq('STALE_COLLECTION_EXCLUDED').mean())
    audit['stale_only']=stale.reindex(audit.index).fillna(0)>=.9
    audit['usable']=~(audit['partial']|audit['stale_only'])
    seg=0;segments={}
    for date,row in audit.iterrows():
        if row['partial']:seg+=1
        if row['usable']:segments[pd.Timestamp(date)]=seg
    cal=pd.DatetimeIndex(sorted(segments));df=df[df['collection_date'].isin(cal)].copy()
    df=df[(df['trading_date']==df['collection_date']) & df['status'].isin(['TRADED_VALID','ZERO_VOLUME_NO_TRADE'])].copy()
    df=df[~df.duplicated(['code','collection_date'],keep=False)]
    df['code']=df['code'].str.zfill(6)
    # Full common calendar per stock, not compressed to next observed quote.
    codes=sorted(df['code'].unique());panel=pd.MultiIndex.from_product([codes,cal],names=['code','collection_date']).to_frame(index=False)
    panel=panel.merge(df[['code','collection_date','name','market','close','volume','status']],on=['code','collection_date'],how='left',validate='one_to_one')
    panel.sort_values(['code','collection_date'],inplace=True);panel.reset_index(drop=True,inplace=True)
    panel['segment']=panel['collection_date'].map(segments)
    panel['valid']=panel['status'].eq('TRADED_VALID') & panel['close'].gt(0) & panel['volume'].gt(0)
    g=panel.groupby('code',sort=False)
    prev_close=g['close'].shift(1);prev_vol=g['volume'].shift(1)
    adjacent=g['segment'].shift(1).eq(panel['segment'])&prev_close.gt(0)&panel['close'].gt(0)
    jump=(panel['close']/prev_close-1).abs()
    panel['break']=adjacent&((jump>.50)|((panel['volume'].fillna(0).eq(0)|prev_vol.fillna(0).eq(0))&jump.gt(1e-10)))
    # All definitions share strict contiguous validity; rolling N excludes current day.
    invalid=(~panel['valid']|panel['break']).astype('int8')
    segment_change=g['segment'].shift(1).ne(panel['segment'])
    invalid=invalid|segment_change.astype('int8')
    for n in (1,7,20,60):
        shifted_vol=g['volume'].shift(1)
        sums=shifted_vol.groupby(panel['code']).transform(lambda s:s.rolling(n,min_periods=n).mean())
        failures=invalid.groupby(panel['code']).transform(lambda s:s.shift(1).rolling(n,min_periods=n).sum())
        ok=panel['valid']&~panel['break']&failures.eq(0)&sums.gt(0)
        panel[f'r{n}']=(panel['volume']/sums).where(ok)
    median=g['volume'].shift(1).groupby(panel['code']).transform(lambda s:s.rolling(20,min_periods=20).median())
    panel['rmed20']=(panel['volume']/median).where(panel['r20'].notna()&median.gt(0))
    for h in (1,3,5,10,20):
        future_fail=pd.Series(0,index=panel.index,dtype='int16')
        for k in range(1,h+1):
            future_fail+=((~g['valid'].shift(-k).eq(True)) | g['break'].shift(-k).ne(False) | g['segment'].shift(-k).ne(panel['segment'])).astype('int16')
        panel[f'f{h}']=(g['close'].shift(-h)/panel['close']-1).where(panel['valid']&~panel['break']&future_fail.eq(0))
    chosen=panel[panel[['r1','r7','r20','r60','rmed20']].notna().any(axis=1)].copy()
    # names and markets from shard data: forward/back fill per stock, not from untrusted external source
    for c in ['name','market']:
        chosen[c]=chosen[c].fillna(chosen['code'].map(df.dropna(subset=[c]).drop_duplicates('code').set_index('code')[c]))
    chosen['collection_date']=chosen['collection_date'].dt.strftime('%Y-%m-%d')
    # Map sector from an optional supplied mapping or a known master-universe CSV.
    sector_file=args.sector_file.expanduser() if args.sector_file else Path.home()/'stock_analysis/step08g_final/step08g4_master_universe.csv'
    sector_col=None
    if sector_file.is_file():
        mapping=pd.read_csv(sector_file,dtype=str,encoding='utf-8-sig',low_memory=False)
        code_col=next((c for c in ('code','stock_code','ticker','종목코드') if c in mapping.columns),None)
        sector_col=next((c for c in ('sector','industry','업종','업종명','sector_name','industry_name','master_sector','master_industry','wics_sector') if c in mapping.columns),None)
        if code_col and sector_col:
            mapping[code_col]=mapping[code_col].str.strip().str.zfill(6)
            sector_map=mapping.dropna(subset=[sector_col]).drop_duplicates(code_col).set_index(code_col)[sector_col]
            chosen['sector']=chosen['code'].map(sector_map).fillna('미분류')
        else:
            chosen['sector']='미분류'
            print(f'업종 열을 찾지 못했습니다: {sector_file} / 열 목록: {list(mapping.columns)}',flush=True)
    else:
        chosen['sector']='미분류'
        print(f'업종 매핑 파일 없음: {sector_file}',flush=True)
    print(f'업종 분류: {chosen.loc[chosen.sector.ne("미분류"),"code"].nunique():,}종목 / 미분류 {chosen.loc[chosen.sector.eq("미분류"),"code"].nunique():,}종목',flush=True)
    cols=['collection_date','code','name','market','volume','r1','r7','r20','r60','rmed20','f1','f3','f5','f10','f20','sector']
    data=[]
    for row in chosen[cols].itertuples(index=False,name=None):
        data.append([None if pd.isna(x) else (round(float(x),7) if isinstance(x,(float,np.floating)) else (int(x) if isinstance(x,(int,np.integer)) else str(x))) for x in row])
    packed=base64.b64encode(gzip.compress(json.dumps(data,ensure_ascii=False,separators=(',',':')).encode(),compresslevel=6)).decode()
    archive='<p class="muted">기존 보고서 미첨부. 동적 분석은 위 섹션에서 확인할 수 있습니다.</p>'
    if args.report:
        old=args.report.expanduser().read_text(encoding='utf-8')
        # Preserve exact legacy report as a separate iframe document embedded via srcdoc.
        from html import escape
        archive='<h2>6. 기존 보고서 (고정 스냅샷)</h2><p class="muted">이전 시점의 정적 통계입니다. 위 실험 결과와 독립적이며 기준 변경에 따라 바뀌지 않습니다.</p><iframe loading="lazy" title="기존 연구 보고서" srcdoc="'+escape(old,quote=True)+'"></iframe>'
    out=HTML.replace('__ARCHIVE__',archive).replace('__PACK__',packed).replace('__META__',json.dumps({'dates':len(paths)},ensure_ascii=False))
    target=args.output.expanduser().resolve();target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists():raise SystemExit(f'출력 파일이 이미 있습니다. 덮어쓰기 방지: {target}')
    target.write_text(out,encoding='utf-8')
    print(f'완료: {target} | 동적 분석 가능 관측 {len(data):,}건 | {target.stat().st_size/1024/1024:.1f} MiB',flush=True)


# Final 591-day orchestration and concise audit.
import csv, html as html_lib
from datetime import datetime
# Simpler robust match for both quote types.
SECTOR_PAT=re.compile(r'업종명\s*[:：]\s*<a\b[^>]*type=upjong[^>]*>(.*?)</a>',re.I|re.S)
TAG_PAT=re.compile(r'<[^>]+>')

def main_final():
    ap=argparse.ArgumentParser(description='Verify 591-day research and build self-contained final HTML')
    ap.add_argument('--run',type=Path,default=Path.home()/'stock_analysis/full_volume_research/full_baseline_20261115')
    ap.add_argument('--output-dir',type=Path,default=None)
    ap.add_argument('--sector-file',type=Path,default=None)
    ap.add_argument('--scan-dates',type=int,default=2)
    ap.add_argument('--verify-only',action='store_true')
    a=ap.parse_args();run=a.run.expanduser()
    shards=sorted((run/'daily_shards').glob('????-??-??.csv'))
    print('=== 최종 데이터 확인 ===',flush=True)
    print(f'날짜 CSV: {len(shards)}/591',flush=True)
    if len(shards)!=591:raise SystemExit('591일 미완료: HTML 생성 중단')
    for name in ['volume_spike_events.csv','event_return_summary.csv','collection_quality.csv','panel_daily_quality.csv','price_discontinuity_review.csv']:
        path=run/name
        if not path.exists():print(f'{name}: 없음',flush=True);continue
        with path.open('r',encoding='utf-8-sig',newline='') as f:
            rd=csv.reader(f);header=next(rd,[]);count=sum(1 for _ in rd)
        print(f'{name}: {count:,}행',flush=True)
    cq=run/'collection_quality.csv';pq=run/'panel_daily_quality.csv'
    if cq.exists() and pq.exists():
        c=pd.read_csv(cq);q=pd.read_csv(pq)
        cdate='date' if 'date' in c else 'collection_date'
        pdate='collection_date' if 'collection_date' in q else 'date'
        missing=sorted(set(c[cdate].astype(str))-set(q[pdate].astype(str)))
        print(f'수집일 중 패널 품질 기록에 없는 날짜: {len(missing)}일',flush=True)
        print('일부 날짜:',', '.join(missing[:12]),flush=True)
        for flag in ('partial','stale_only','usable'):
            if flag in c:print(f'collection_quality {flag} 값별 건수: {c[flag].astype(str).value_counts().to_dict()}',flush=True)
    ev=run/'volume_spike_events.csv'
    if ev.exists():
        e=pd.read_csv(ev,dtype={'code':str},low_memory=False)
        e['code']=e['code'].str.zfill(6)
        matches=e[(e['code']=='373110')&(e['collection_date'].astype(str)=='2025-08-05')]
        if len(matches):
            print('엑셀세라퓨틱스 2025-08-05:',matches[['volume_ratio','ret_1d','ret_3d','ret_5d','ret_10d']].to_dict('records')[:2],flush=True)
        else:print('엑셀세라퓨틱스 사건: 이벤트 CSV에서 미발견',flush=True)
    if a.verify_only:return
    output=a.output_dir or (Path.home()/'stock_analysis'/('volume_final_591d_'+datetime.now().strftime('%Y%m%d_%H%M%S')))
    if output.exists():raise SystemExit(f'덮어쓰기 방지: {output} 폴더가 이미 존재함')
    output.mkdir(parents=True,exist_ok=False)
    mapping=a.sector_file
    if mapping is None:
        candidates=[Path.home()/'stock_analysis/sector_dynamic_20d/sector_mapping_from_html.csv']
        mapping=next((p for p in candidates if p.is_file()),None)
    if mapping is None:
        print(f'업종 매핑이 없어 최신 {a.scan_dates}개 수집일에서 읽기 전용 추출 시작',flush=True)
        src=Path('/mnt/data/stock')
        if not src.is_dir():raise SystemExit('업종 추출 원본 경로 없음: /mnt/data/stock')
        dates=sorted((x for x in src.iterdir() if x.is_dir() and re.fullmatch(r'\d{4}-\d{2}-\d{2}',x.name)),reverse=True)[:a.scan_dates]
        found={}
        for d in dates:
            n=0
            for file in d.glob('*.html'):
                if not re.fullmatch(r'[A-Za-z0-9]{6}',file.stem):continue
                code=file.stem.upper()
                if code in found:continue
                try:
                    with file.open('r',encoding='utf-8',errors='replace') as f:raw=f.read()
                    match=SECTOR_PAT.search(raw)
                    if match:
                        sector=html_lib.unescape(TAG_PAT.sub('',match.group(1))).strip()
                        if sector:found[code]=(sector,d.name);n+=1
                except OSError:pass
            print(f'{d.name}: 신규 업종 {n:,}개',flush=True)
        mapping=output/'sector_mapping_from_html.csv'
        with mapping.open('x',newline='',encoding='utf-8-sig') as f:
            w=csv.writer(f);w.writerow(['code','sector','source_date']);w.writerows((code,*v) for code,v in sorted(found.items()))
        print(f'업종 매핑: {len(found):,}종목',flush=True)
    else:
        print('기존 업종 매핑 재사용:',mapping,flush=True)
    report=output/'volume_dynamic_final_591d.html'
    print('=== 최종 동적 HTML 생성 시작 (전체 데이터 재계산, 시간이 걸릴 수 있음) ===',flush=True)
    from argparse import Namespace
    build(Namespace(run=run,output=report,sector_file=mapping,report=None,min_coverage=.8))
    print('최종 HTML:',report,flush=True)
    print('주의: 업종은 네이버 동종업종비교 기준의 최신 분류일 수 있으며, 과거 시점 업종과 다를 수 있습니다.',flush=True)

if __name__=='__main__':main_final()
