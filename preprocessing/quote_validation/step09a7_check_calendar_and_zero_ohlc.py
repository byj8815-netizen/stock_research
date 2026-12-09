#!/usr/bin/env python3
"""9-A-7: inspect non-trading-day duplicates and zero-OHLC cases. Source HTML read-only."""
import argparse
import csv
import re
from pathlib import Path
from datetime import datetime
from collections import Counter
from bs4 import BeautifulSoup

ROOT = Path('/mnt/data/stock')
OUT = Path.home() / 'stock_analysis' / 'step09a'
DATE_RE = re.compile(r'(20\d{2})년\s*(\d{1,2})월\s*(\d{1,2})일')
CODE_RE = re.compile(r'종목코드\s+([0-9A-Z]{6})')
NUM_RE = re.compile(r'([\d,]+)')

def quote(path):
    soup = BeautifulSoup(path.read_bytes(), 'html.parser')
    for dt in soup.find_all('dt'):
        if dt.get_text(' ', strip=True) != '종목 시세 정보':
            continue
        dl = dt.find_parent('dl')
        if not dl: continue
        vals = [dd.get_text(' ', strip=True) for dd in dl.find_all('dd')]
        joined = ' | '.join(vals)
        d = DATE_RE.search(joined)
        code = CODE_RE.search(joined)
        def field(label):
            for v in vals:
                if v.startswith(label+' '):
                    n = NUM_RE.search(v[len(label):])
                    return int(n.group(1).replace(',', '')) if n else None
            return None
        return {
            'path': str(path), 'collection_date': path.parent.name,
            'quote_date': f'{int(d[1]):04d}-{int(d[2]):02d}-{int(d[3]):02d}' if d else '',
            'code': code.group(1) if code else '',
            'close': field('현재가'), 'open': field('시가'),
            'high': field('고가'), 'low': field('저가'),
            'volume': field('거래량'), 'previous_close': field('전일가'),
            'closed': '장마감' in joined,
            'raw_quote': joined[:900],
        }
    return {'path': str(path), 'collection_date': path.parent.name, 'error': 'NO_QUOTE_DL'}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', type=Path, default=ROOT)
    ap.add_argument('--code', default='000180')
    ap.add_argument('--date', default='2026-04-15')
    ap.add_argument('--window-days', type=int, default=10)
    ap.add_argument('--holiday-folder', default='2025-06-06')
    ap.add_argument('--holiday-sample', type=int, default=20)
    args = ap.parse_args()
    rows = []
    target = datetime.strptime(args.date, '%Y-%m-%d').date()
    for folder in sorted(args.root.iterdir()):
        if not folder.is_dir(): continue
        try: day = datetime.strptime(folder.name, '%Y-%m-%d').date()
        except ValueError: continue
        if abs((day-target).days) > args.window_days: continue
        candidates = [folder / (args.code+'.html')]
        candidates += list(folder.glob('*_'+args.code+'.html'))
        for path in candidates:
            if path.is_file(): rows.append(quote(path))
    holiday_dir = args.root / args.holiday_folder
    holiday_rows = []
    if holiday_dir.is_dir():
        for path in sorted(holiday_dir.glob('*.html'))[:args.holiday_sample]:
            holiday_rows.append(quote(path))
    print('=== STEP 9-A-7: ZERO-OHLC NEARBY DATES ===')
    print('Target code:', args.code, '| target date:', args.date)
    for r in rows:
        print({k:r.get(k) for k in ['collection_date','quote_date','code','open','high','low','close','volume','previous_close','closed','error']})
    print('=== HOLIDAY FOLDER DATE AUDIT ===')
    print('Folder:', args.holiday_folder, 'sample:', len(holiday_rows))
    print('Quote dates:', dict(Counter(r.get('quote_date','MISSING') for r in holiday_rows)))
    for r in holiday_rows[:5]:
        print({k:r.get(k) for k in ['collection_date','quote_date','code','close','volume','closed','error']})
    print('=== TARGET RAW ACCESSIBILITY QUOTE ===')
    for r in rows:
        if r.get('collection_date') == args.date:
            print(r.get('raw_quote', r.get('error')))
    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / ('audit_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    dest.mkdir(exist_ok=False)
    for name, data in [('step09a7_nearby.csv',rows),('step09a7_holiday_sample.csv',holiday_rows)]:
        cols=['path','collection_date','quote_date','code','open','high','low','close','volume','previous_close','closed','error','raw_quote']
        with (dest/name).open('x',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=cols,extrasaction='ignore'); writer.writeheader(); writer.writerows(data)
    print('Output:', dest)
    print('READ ONLY: HTML source and prior outputs unchanged.')

if __name__ == '__main__': main()
