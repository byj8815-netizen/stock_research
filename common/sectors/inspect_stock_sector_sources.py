#!/usr/bin/env python3
"""Read-only diagnostic of available sector fields in master and historical HTML."""
import argparse, csv, re
from pathlib import Path

ap=argparse.ArgumentParser()
ap.add_argument('--master',type=Path,default=Path.home()/'stock_analysis/step08g_final/step08g4_master_universe.csv')
ap.add_argument('--source',type=Path,default=Path('/mnt/data/stock'))
ap.add_argument('--max-files',type=int,default=12)
a=ap.parse_args()
print('=== 업종 데이터 출처 진단 (읽기 전용) ===')
if a.master.is_file():
    with a.master.open(encoding='utf-8-sig',newline='') as f:
        rd=csv.DictReader(f);print('마스터 열:',rd.fieldnames)
        for i,row in enumerate(rd):
            if i>=3:break
            print('마스터 예시:',{k:v for k,v in row.items() if v and (k in ('code','name','master_market') or re.search('sector|industry|업종|wics',k,re.I))})
else:print('마스터 파일 없음:',a.master)
if not a.source.is_dir():raise SystemExit('원본 디렉터리를 찾지 못함: '+str(a.source))
dirs=sorted((p for p in a.source.iterdir() if p.is_dir() and re.fullmatch(r'\d{4}-\d{2}-\d{2}',p.name)),reverse=True)
patterns=[re.compile(x,re.I) for x in (r'업종',r'산업',r'industry',r'sector',r'WICS')]
seen=0
for folder in dirs[:4]:
    for p in folder.iterdir():
        if p.suffix.lower()!='.html':continue
        seen+=1
        try:
            with p.open(encoding='utf-8',errors='replace') as f:txt=f.read(250000)
            for pat in patterns:
                m=pat.search(txt)
                if m:
                    snippet=re.sub(r'\s+',' ',txt[max(0,m.start()-130):m.end()+230])
                    print(f'HTML 발견 [{folder.name}/{p.name}] [{pat.pattern}]: {snippet[:360]}')
                    break
        except OSError as e:print('읽기 실패:',p,e)
        if seen>=a.max_files:break
    if seen>=a.max_files:break
print('검사 HTML 수:',seen)
print('진단 완료. 원본 및 기존 분석 결과 변경 없음.')
