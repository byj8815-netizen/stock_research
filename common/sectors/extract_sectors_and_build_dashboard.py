#!/usr/bin/env python3
"""Read-only extraction of Naver peer-industry labels and dynamic dashboard rebuild."""
import argparse, csv, re, html, subprocess, sys
from pathlib import Path
from collections import Counter

PAT = re.compile(r'업종명\s*[:：]\s*<a\b[^>]*href\s*=\s*["\'][^"\']*type=upjong[^"\']*["\'][^>]*>(.*?)</a>', re.I|re.S)
TAG = re.compile(r'<[^>]+>')
CODE = re.compile(r'[0-9A-Za-z]{6}\.html$', re.I)

def main():
    p=argparse.ArgumentParser(description='Extract historical Naver peer-industry labels and rebuild dashboard')
    p.add_argument('--source',type=Path,default=Path('/mnt/data/stock'))
    p.add_argument('--run',type=Path,default=Path.home()/'stock_analysis/full_volume_research/full_baseline_20261115')
    p.add_argument('--builder',type=Path,default=Path.home()/'build_dynamic_volume_report_sector_20d.py')
    p.add_argument('--output-dir',type=Path,default=Path.home()/'stock_analysis/sector_dynamic_20d')
    p.add_argument('--scan-dates',type=int,default=8,help='Number of newest collection dates to scan')
    p.add_argument('--no-build',action='store_true')
    a=p.parse_args()
    if not a.source.is_dir():p.error('Source directory not found: '+str(a.source))
    if not a.run.is_dir():p.error('Analysis run not found: '+str(a.run))
    dates=sorted((x for x in a.source.iterdir() if x.is_dir() and re.fullmatch(r'\d{4}-\d{2}-\d{2}',x.name)),reverse=True)[:a.scan_dates]
    if not dates:p.error('No dated folders')
    a.output_dir.mkdir(parents=True,exist_ok=True)
    mapping={}; counts=Counter(); disagreements=[]
    for folder in dates:
        checked=found=0
        for f in folder.iterdir():
            if not f.is_file() or not CODE.fullmatch(f.name):continue
            checked+=1
            code=f.stem.upper()
            try:
                with f.open('r',encoding='utf-8',errors='replace') as fp:
                    content=fp.read()
            except OSError:continue
            m=PAT.search(content)
            if not m:continue
            sector=html.unescape(TAG.sub('',m.group(1))).strip()
            if not sector:continue
            found+=1
            if code in mapping:
                if mapping[code][0]!=sector:
                    disagreements.append((code,mapping[code][0],sector,mapping[code][1],folder.name))
                continue
            mapping[code]=(sector,folder.name)
        print(f'{folder.name}: HTML {checked:,}개 검사, 업종 표기 {found:,}개, 누적 종목 {len(mapping):,}개',flush=True)
    if not mapping:raise SystemExit('No sector labels found. Check source HTML encoding/structure.')
    out=a.output_dir/'sector_mapping_from_html.csv'
    if out.exists():raise SystemExit(f'Output already exists, refusing to overwrite: {out} (choose another --output-dir)')
    with out.open('x',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(['code','sector','source_date']);w.writerows((code,*vals) for code,vals in sorted(mapping.items()))
    conflicts=a.output_dir/'sector_conflicts_review.csv'
    with conflicts.open('x',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(['code','newest_sector','older_sector','newest_date','older_date']);w.writerows(disagreements)
    print(f'업종 매핑: {out}\n추출 종목: {len(mapping):,}개, 서로 다른 업종 표기 검토: {len(disagreements):,}건')
    print('주의: 네이버 동종업종비교 기준이며 KRX 공식 업종과 다를 수 있습니다. 가장 최신 날짜의 업종을 채택합니다.')
    if a.no_build:return
    if not a.builder.is_file():raise SystemExit('Builder missing: '+str(a.builder)+'; use --no-build or upload builder first')
    target=a.output_dir/'volume_dynamic_sector_20d.html'
    cmd=[sys.executable,str(a.builder),'--run',str(a.run),'--sector-file',str(out),'--output',str(target)]
    print('대시보드 생성 시작:', ' '.join(cmd),flush=True)
    subprocess.run(cmd,check=True)
    print('완료:',target)
if __name__=='__main__':main()
