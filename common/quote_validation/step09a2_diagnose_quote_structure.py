#!/usr/bin/env python3
"""Read-only diagnostics for Naver Finance quote markup. No source writes."""
from pathlib import Path
from bs4 import BeautifulSoup
import argparse, json, re

p=argparse.ArgumentParser()
p.add_argument('--sample',type=Path,default=Path('/mnt/data/stock/2024-10-24/092300.html'))
p.add_argument('--out-root',type=Path,default=Path.home()/'stock_analysis'/'step09a')
a=p.parse_args()
if not a.sample.is_file(): p.error('Missing HTML: '+str(a.sample))
soup=BeautifulSoup(a.sample.read_bytes(),'html.parser')
report={'path':str(a.sample),'title':soup.title.get_text(' ',strip=True) if soup.title else None,'meta':[],'candidate_elements':[],'quote_tables':[]}
for m in soup.find_all('meta'):
    value=m.get('content','')
    if any(k in value for k in ('종목코드','거래량','현재가','종목 시세 정보')):
        report['meta'].append({'attrs':dict(m.attrs),'content':value[:700]})
for tag in soup.find_all(['div','p','span','dl','dt','dd','em','strong','script']):
    if tag.name=='script':
        s=tag.string or ''
    else:
        # Only direct text prevents repeating huge ancestor blocks.
        s=' '.join(x.strip() for x in tag.find_all(string=True,recursive=False) if x.strip())
    if not s: continue
    if any(k in s for k in ('종목 시세 정보','장마감','현재가','거래량')):
        report['candidate_elements'].append({'tag':tag.name,'attrs':{k:str(v)[:180] for k,v in tag.attrs.items() if k in ('class','id','name','type')},'text':s[:650]})
        if len(report['candidate_elements'])>=35:break
for i,t in enumerate(soup.find_all('table')):
    rows=[]
    for tr in t.find_all('tr')[:4]:
        cells=tr.find_all(['th','td'],recursive=False)
        rows.append([c.get_text(' ',strip=True)[:100] for c in cells])
    if i in (0,2):report['quote_tables'].append({'index':i,'rows':rows})
print('=== STEP 9-A2 MARKUP DIAGNOSTICS ===')
print(json.dumps(report,ensure_ascii=False,indent=2))
print('READ ONLY: No output files written.')
