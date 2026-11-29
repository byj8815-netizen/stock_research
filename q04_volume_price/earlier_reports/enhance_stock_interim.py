#!/usr/bin/env python3
"""Improve an existing interim HTML without modifying source data or running jobs."""
import argparse,base64,io,re,html
from pathlib import Path
from bs4 import BeautifulSoup
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

HEADERS={'status':'상태','rows':'관측치','date':'수집일','total_files':'전체 HTML','selected_rows':'대상 종목','valid_rows':'유효 거래','zero_volume_rows':'거래량 0','stale_rows':'이전 시세','parse_errors':'파싱 오류','other_rows':'기타','market':'시장','stocks':'종목 수','valid':'유효 관측치','code':'종목코드','name':'종목명','observed_days':'관측 일수','valid_days':'유효 일수','first_seen':'최초 관측','last_seen':'최종 관측','zero_volume':'거래량 0','unobserved_folder_days':'미관측 폴더 수','valid_ratio_of_observed_pct':'유효 비율(%)','threshold':'급증 기준','horizon_days':'이후 일수','events':'사건 수','valid_returns':'수익률 계산 수','mean_return_pct':'평균 수익률(%)','median_return_pct':'중앙값(%)','positive_pct':'상승 비율(%)','collection_date':'사건 날짜','close':'종가(원)','volume':'거래량(주)','volume_ratio':'거래량 배율','return_1d_pct':'1일 후(%)','return_3d_pct':'3일 후(%)','return_5d_pct':'5일 후(%)','return_10d_pct':'10일 후(%)'}
STATUS={'TRADED_VALID':'정상 거래','STALE_COLLECTION_EXCLUDED':'이전 시세·제외','ZERO_VOLUME_NO_TRADE':'거래량 0','REVIEW_OTHER_FLAGS':'추가 검토','PARSE_ERROR':'파싱 오류'}

def main():
 p=argparse.ArgumentParser();p.add_argument('--html',type=Path,required=True);p.add_argument('--shards',type=Path);p.add_argument('--output',type=Path,required=True);args=p.parse_args()
 soup=BeautifulSoup(args.html.read_text(encoding='utf-8'),'html.parser')
 tables=soup.select('table');dfs=[]
 for t in tables:
  try: dfs.append(pd.read_html(io.StringIO(str(t)))[0])
  except Exception: dfs.append(pd.DataFrame())
 names={}
 for df in dfs:
  if {'code','name'}.issubset(df.columns):
   for _,r in df.iterrows():
    if pd.notna(r['name']):names[str(r['code']).zfill(6)]=str(r['name'])
 if args.shards and args.shards.exists():
  # Read only two columns, and only until all missing names in top-event table are found.
  target=set()
  if len(dfs)>5 and 'code' in dfs[5]:target={str(x).zfill(6) for x in dfs[5]['code']}
  missing=target-set(names)
  for f in sorted(args.shards.glob('*.csv')):
   if not missing:break
   if not f.with_suffix('.json').exists():continue
   try:
    x=pd.read_csv(f,usecols=['code','name'],dtype=str,encoding='utf-8-sig').dropna()
    for c,n in zip(x.code,x.name):
     c=c.zfill(6)
     if c in missing:names[c]=n;missing.remove(c)
   except Exception:continue
 # Ensure source report never claims names not verifiable.
 if len(tables)>5:
  table=tables[5];header=table.select_one('thead tr'); th=soup.new_tag('th');th.string='종목명';header.insert(1,th)
  for tr in table.select('tbody tr'):
   cells=tr.find_all('td',recursive=False)
   if not cells:continue
   code=cells[0].get_text(strip=True).zfill(6)
   cells[0].string=code
   td=soup.new_tag('td');td.string=names.get(code,'미확인')
   if code not in names:td['class']='unresolved'
   tr.insert(1,td)
 for table in tables:
  for th in table.select('th'):
   th.string=HEADERS.get(th.get_text(strip=True),th.get_text(strip=True))
  for td in table.select('td'):
   if td.get_text(strip=True) in STATUS:td.string=STATUS[td.get_text(strip=True)]
  wrapper=soup.new_tag('div',attrs={'class':'table-scroll'});table.wrap(wrapper)
  table['class']=['data','enhanced-table']
  if table is tables[-1]:
   wrapper['id']='spike-table'
   inp=soup.new_tag('input',attrs={'type':'search','id':'stock-search','placeholder':'종목명 또는 종목코드로 검색','aria-label':'종목 검색'})
   wrapper.insert_before(inp)
 # Embed charts based on actual table data, independent of external PNG assets.
 plt.rcParams['font.family']=['NanumSquare','DejaVu Sans']
 plt.rcParams['axes.unicode_minus']=False
 def chart(fig):
  buf=io.BytesIO();fig.savefig(buf,format='png',dpi=150,bbox_inches='tight',facecolor='white');plt.close(fig)
  tag=soup.new_tag('img',attrs={'src':'data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode(),'class':'embedded-chart'})
  return tag
 def section(title,chart_el,description):
  box=soup.new_tag('section',attrs={'class':'viz-card'});h=soup.new_tag('h3');h.string=title;box.append(h);box.append(chart_el)
  cap=soup.new_tag('p',attrs={'class':'muted'});cap.string=description;box.append(cap);return box
 if len(dfs)>4:
  summary=dfs[4].copy()
  for c in ['mean_return_pct','median_return_pct','positive_pct','valid_returns','horizon_days']:summary[c]=pd.to_numeric(summary[c],errors='coerce')
  fig,ax=plt.subplots(figsize=(10,4.2));xs=[1,3,5,10]
  for label,group in summary.groupby('threshold',sort=True):
   group=group.set_index('horizon_days').reindex(xs)
   ax.plot(xs,group.mean_return_pct,marker='o',linewidth=2,label=str(label))
  ax.axhline(0,color='#8a98a8',lw=1);ax.set_xticks(xs);ax.set_xlabel('급증 이후 관측 일수');ax.set_ylabel('평균 수익률 (%)');ax.legend(title='거래량 급증');ax.grid(alpha=.16);fig.tight_layout()
  sec=section('거래량 급증 이후 평균 수익률',chart(fig),'수집된 날짜 기준의 잠정 수익률. 시장 수익률을 차감하지 않았고 통계적 유의성은 검증하지 않았습니다.')
  tables[4].parent.insert_before(sec)
  fig,ax=plt.subplots(figsize=(10,4.2))
  for label,group in summary.groupby('threshold',sort=True):
   group=group.set_index('horizon_days').reindex(xs)
   ax.plot(xs,group.median_return_pct,marker='s',linewidth=2,label=str(label))
  ax.axhline(0,color='#8a98a8',lw=1);ax.set_xticks(xs);ax.set_xlabel('급증 이후 관측 일수');ax.set_ylabel('중앙값 수익률 (%)');ax.legend(title='거래량 급증');ax.grid(alpha=.16);fig.tight_layout()
  tables[4].parent.insert_before(section('평균과 다른 중앙값의 흐름',chart(fig),'극단적인 상승 종목이 평균을 끌어올리는지 확인할 수 있습니다.'))
  fig,ax=plt.subplots(figsize=(10,4.2))
  for label,group in summary.groupby('threshold',sort=True):
   group=group.set_index('horizon_days').reindex(xs)
   ax.plot(xs,group.positive_pct,marker='o',linewidth=2,label=str(label))
  ax.axhline(50,color='#8a98a8',lw=1,linestyle='--');ax.set_xticks(xs);ax.set_xlabel('급증 이후 관측 일수');ax.set_ylabel('상승 종목 비율 (%)');ax.legend(title='거래량 급증');ax.grid(alpha=.16);fig.tight_layout()
  tables[4].parent.insert_before(section('거래량 급증 이후 상승 확률',chart(fig),'50% 기준선을 함께 표시했습니다. 상승 확률이 50%보다 낮아도 평균 수익률은 양수일 수 있습니다.'))
 if len(dfs)>2:
  market=dfs[2].copy();market['valid']=pd.to_numeric(market['valid'],errors='coerce');market['rows']=pd.to_numeric(market['rows'],errors='coerce')
  fig,ax=plt.subplots(figsize=(9,3.4));xs=range(len(market));ax.barh(list(xs),market.valid,label='유효 거래');ax.barh(list(xs),(market.rows-market.valid),left=market.valid,label='기타 상태');ax.set_yticks(list(xs),market.market);ax.xaxis.set_major_formatter(FuncFormatter(lambda v,p:f'{v/10000:.0f}만'));ax.legend();ax.set_xlabel('관측치 수');fig.tight_layout()
  tables[2].parent.insert_before(section('시장별 관측치 구성',chart(fig),'시장별 관측치 수는 서로 다르며, 단순 합계로 시장 간 수익률을 비교할 수 없습니다.'))
 if len(dfs)>0:
  stat=dfs[0].copy();stat['rows']=pd.to_numeric(stat.rows,errors='coerce')
  fig,ax=plt.subplots(figsize=(8,3.2));labels=[STATUS.get(x,x) for x in stat.status];ax.barh(labels[::-1],stat.rows.to_numpy()[::-1]);ax.xaxis.set_major_formatter(FuncFormatter(lambda v,p:f'{v/10000:.0f}만'));ax.set_xlabel('관측치 수');fig.tight_layout()
  tables[0].parent.insert_before(section('데이터 품질 상태 분포',chart(fig),'이전 시세와 거래량 0은 파싱 오류와 구분하여 표시했습니다.'))
 if len(dfs)>1:
  daily=dfs[1].copy();daily['valid_rows']=pd.to_numeric(daily.valid_rows,errors='coerce')
  fig,ax=plt.subplots(figsize=(9,3.2));ax.plot(daily.date.astype(str),daily.valid_rows,marker='o');ax.tick_params(axis='x',rotation=55);ax.set_ylabel('유효 관측치');ax.grid(alpha=.2);fig.tight_layout()
  tables[1].parent.insert_before(section('최근 15개 수집일의 유효 데이터',chart(fig),'표에 포함된 최근 15개 날짜만 시각화했습니다. 전체 시계열이 아닙니다.'))
 # Hide broken image tags from original when PNGs are not included.
 for fig in soup.select('figure'):
  img=fig.find('img')
  if img and img.get('src','').endswith('.png') and not img.get('src','').startswith('data:'):
   fig.decompose()
 css='''
 :root{--ink:#152b3b;--muted:#667b8d;--line:#dfe8ef;--surface:#fff;--bg:#f5f8fb}
 body{max-width:1200px!important;background:var(--bg)!important;color:var(--ink)!important;margin:30px auto!important;padding:0 24px!important}
 h1{font-size:30px!important;letter-spacing:-.7px}h2{margin-top:42px!important;color:#163954!important}
 .stats{display:grid!important;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px!important}
 .tile{box-shadow:0 4px 18px rgba(20,50,70,.05);min-width:0!important}.tile b{color:#145b87;font-size:27px!important}
 .viz-card{background:#fff;border:1px solid var(--line);border-radius:15px;padding:18px 20px;margin:22px 0;box-shadow:0 3px 14px rgba(30,60,90,.035)}
 .viz-card h3{margin:0 0 8px;font-size:17px}.embedded-chart{width:100%;max-width:100%;border:0!important}
 .table-scroll{overflow-x:auto;border:1px solid var(--line);border-radius:12px;background:white;margin:16px 0}
 .enhanced-table{width:100%;border-collapse:collapse;white-space:nowrap;font-size:12px!important}
 .enhanced-table th{background:#eef4f8!important;color:#35536a;position:sticky;top:0}
 .enhanced-table td,.enhanced-table th{padding:10px 11px!important;border-bottom:1px solid #edf1f5!important}
 .enhanced-table tr:hover td{background:#f5faff}
 .unresolved{color:#9c6d27;font-style:italic}
 #stock-search{display:block;padding:11px 14px;border:1px solid #b9cad8;border-radius:10px;min-width:290px;width:min(100%,420px);margin-top:14px;font:inherit}
 .warn{border-radius:0 12px 12px 0}
 '''
 style=soup.new_tag('style');style.string=css;soup.head.append(style)
 script=soup.new_tag('script');script.string='''document.addEventListener('DOMContentLoaded',()=>{const q=document.getElementById('stock-search'),t=document.querySelector('#spike-table table');if(!q||!t)return;q.addEventListener('input',()=>{const term=q.value.trim().toLowerCase();t.querySelectorAll('tbody tr').forEach(r=>r.hidden=!r.textContent.toLowerCase().includes(term));});});''';soup.body.append(script)
 note=soup.new_tag('p',attrs={'class':'muted'});note.string='편집본 안내: 그래프는 업로드된 보고서 표의 수치로 재구성했습니다. 종목명은 해당 보고서 또는 서버 CSV에서 확인된 경우에만 표시합니다. 원본 결과·분석 코드는 수정하지 않았습니다.'
 soup.select_one('h1').insert_after(note)
 args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(str(soup),encoding='utf-8')
 print('개선된 HTML:',args.output)
 print('종목명 확인:',sum(1 for tr in tables[-1].select('tbody tr') if '미확인' not in tr.get_text()),'/',len(tables[-1].select('tbody tr')))
if __name__=='__main__':main()
