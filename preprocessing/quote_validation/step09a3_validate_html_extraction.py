#!/usr/bin/env python3
"""Step 9-A: conservative read-only Naver Finance HTML extraction pilot.

Reads a small deterministic sample, never writes to the source tree.
Output is a new timestamped directory under ~/stock_analysis/step09a/.
"""
import argparse
import csv
import re
from datetime import datetime
from pathlib import Path
from bs4 import BeautifulSoup

FIELDS = ['file','date','code','name','market','capture_time','market_closed','close','previous_close','open','high','low','volume','change','pct_change','table_close','quality_status','quality_flags','source']
NUM = r'([+-]?[\d,]+(?:\.\d+)?)'

def number(text):
    return float(text.replace(',','')) if '.' in text else int(text.replace(',',''))

def grab(text, label):
    m = re.search(r'(?<!\S)' + re.escape(label) + r'\s*' + NUM, text)
    return number(m.group(1)) if m else None

def parse_file(path):
    date = path.parent.name
    code = path.stem.upper()
    flags = []
    row = dict.fromkeys(FIELDS)
    row.update(file=str(path),date=date,code=code)
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date): flags.append('INVALID_FOLDER_DATE')
    if not re.fullmatch(r'[0-9A-Z]{6}', code): flags.append('INVALID_FILENAME_CODE')
    try:
        soup = BeautifulSoup(path.read_bytes(), 'html.parser')
        # The stock-specific accessibility summary is in a <dl> whose <dt>
        # says "종목 시세 정보"; its <dd> siblings hold quote/date/volume.
        # Do not scan unrelated comparison/recommendation tables.
        quote = ''
        for dt in soup.find_all('dt'):
            if dt.get_text(' ', strip=True) != '종목 시세 정보':
                continue
            dl = dt.find_parent('dl')
            if dl is None:
                continue
            parts = [dd.get_text(' ', strip=True) for dd in dl.find_all('dd')]
            candidate = ' '.join(parts)
            if '종목코드' in candidate and '현재가' in candidate and '거래량' in candidate:
                quote = candidate
                break
        row['source'] = 'accessibility_dl' if quote else 'missing_accessibility_dl'
        if not quote:
            flags.append('NO_STOCK_QUOTE_DL')
        else:
            m = re.search(r'종목명\s+(.+?)\s+종목코드\s+([0-9A-Z]{6})\s+(코스피|코스닥|KOSPI|KOSDAQ)',quote)
            if m:
                row['name'], embedded_code, row['market'] = m.groups()
                if embedded_code != code: flags.append('CODE_MISMATCH')
            else: flags.append('UNPARSEABLE_STOCK_ID')
            m = re.search(r'(20\d{2})년\s*(\d{1,2})월\s*(\d{1,2})일\s*(\d{1,2})시\s*(\d{1,2})분\s*기준\s*(장마감|장중)', quote)
            if m:
                y,mo,d,h,mi,status = m.groups()
                quote_date=f'{int(y):04d}-{int(mo):02d}-{int(d):02d}'
                row['capture_time']=f'{int(h):02d}:{int(mi):02d}'
                row['market_closed'] = status == '장마감'
                if quote_date != date: flags.append('QUOTE_DATE_MISMATCH')
                if status != '장마감': flags.append('NOT_MARKET_CLOSED')
            else:
                flags.append('CLOSE_STATUS_UNKNOWN')
            for label, col in [('현재가','close'),('전일가','previous_close'),('시가','open'),('고가','high'),('저가','low'),('거래량','volume')]:
                row[col] = grab(quote, label)
                if row[col] is None: flags.append('MISSING_'+col.upper())
            cm = re.search(r'전일대비\s*(상승|하락|보합)\s*'+NUM,quote)
            if cm:
                row['change'] = number(cm.group(2)) * (-1 if cm.group(1)=='하락' else 0 if cm.group(1)=='보합' else 1)
            pm = re.search(r'(마이너스|플러스)?\s*'+NUM+r'\s*퍼센트',quote)
            if pm: row['pct_change']=number(pm.group(2))*(-1 if pm.group(1)=='마이너스' else 1)
        # Cross-check with the first dated close in the '날짜 | 종가' table.
        tables = soup.find_all('table')
        for t in tables:
            trs=t.find_all('tr')
            if not trs: continue
            header=' '.join(trs[0].stripped_strings)
            if not ('날짜' in header and '종가' in header): continue
            for tr in trs[1:]:
                cells=tr.find_all(['td','th'],recursive=False)
                if len(cells)<2: continue
                day=cells[0].get_text(' ',strip=True)
                if re.fullmatch(r'\d{1,2}/\d{1,2}',day):
                    month,dd=map(int,day.split('/'))
                    if date.endswith(f'{month:02d}-{dd:02d}'):
                        val=re.search(NUM,cells[1].get_text(' ',strip=True))
                        if val: row['table_close']=number(val.group(1))
                    break
            break
        if row['table_close'] is not None and row['close'] is not None and row['table_close'] != row['close']:
            flags.append('TABLE_CLOSE_MISMATCH')
        if row['close'] is not None and row['close'] <= 0: flags.append('INVALID_CLOSE')
        if row['volume'] is not None and row['volume'] < 0: flags.append('INVALID_VOLUME')
        if all(row[k] is not None for k in ['open','high','low','close']):
            if not (row['low'] <= row['open'] <= row['high'] and row['low'] <= row['close'] <= row['high']):
                flags.append('OHLC_INCONSISTENT')
        if row['previous_close'] and row['close'] is not None and row['change'] is not None:
            if row['close']-row['previous_close'] != row['change']: flags.append('CHANGE_INCONSISTENT')
    except Exception as exc:
        flags.append('PARSE_ERROR_'+type(exc).__name__)
    row['quality_flags']=';'.join(sorted(set(flags)))
    row['quality_status']='PASS' if not flags else 'REVIEW'
    return row

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--sample',type=Path,default=Path('/mnt/data/stock/2024-10-24/092300.html'))
    p.add_argument('--limit',type=int,default=20,help='Maximum number of HTML files from sample date (including sample)')
    p.add_argument('--out-root',type=Path,default=Path.home()/'stock_analysis'/'step09a')
    args=p.parse_args()
    if not args.sample.is_file(): p.error('Sample HTML does not exist: '+str(args.sample))
    if args.limit<1 or args.limit>100: p.error('--limit must be between 1 and 100')
    paths=[args.sample]
    for path in sorted(args.sample.parent.glob('*.html')):
        if path != args.sample:
            paths.append(path)
        if len(paths)>=args.limit: break
    # Exclusive directory creation avoids overwriting any previous results.
    base=args.out_root
    base.mkdir(parents=True,exist_ok=True)
    run_id=datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    out=base/('pilot_'+run_id)
    out.mkdir(exist_ok=False)
    results=[parse_file(path) for path in paths]
    with (out/'step09a_extracted_sample.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=FIELDS)
        writer.writeheader();writer.writerows(results)
    counts={}
    for r in results:
        counts[r['quality_status']]=counts.get(r['quality_status'],0)+1
    with (out/'step09a_quality_summary.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f);writer.writerow(['quality_status','count'])
        for k,v in sorted(counts.items()):writer.writerow([k,v])
    print('=== STEP 9-A PILOT ===')
    print('Sample files:',len(results),'PASS:',counts.get('PASS',0),'REVIEW:',counts.get('REVIEW',0))
    for r in results[:5]:
        print(r['date'],r['code'],'close=',r['close'],'volume=',r['volume'],'status=',r['quality_status'],'flags=',r['quality_flags'])
    print('Output:',out)
    print('NOTE: Source HTML is read-only; this pilot does not adjust prices for corporate actions.')

if __name__=='__main__': main()
