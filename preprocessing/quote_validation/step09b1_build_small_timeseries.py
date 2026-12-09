#!/usr/bin/env python3
"""9-B-1: read-only, capped, three-date stock time-series smoke test.

Requires step09a3_validate_html_extraction.py beside this script.
No original HTML or previous output is ever changed.
"""
import argparse
import csv
import importlib.util
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

DEFAULT_MASTER = Path.home() / 'stock_analysis/step08g_final/step08g4_master_universe.csv'
DEFAULT_DATES = ('2024-03-27', '2025-06-06', '2026-04-15')
CODE_PATTERN = re.compile(r'([0-9A-Z]{6})$', re.I)
DATE_PATTERN = re.compile(r'(20\d{2})년\s*(\d{1,2})월\s*(\d{1,2})일')


def stock_code(stem):
    m = CODE_PATTERN.search(stem.upper())
    if not m:
        return None
    prefix = stem[:-6]
    if prefix and not prefix.endswith('_'):
        return None
    return m.group(1)


def find_column(cols, exact, contains=()):
    lower = {c.lower().strip(): c for c in cols}
    for key in exact:
        if key.lower() in lower:
            return lower[key.lower()]
    for c in cols:
        if any(s.lower() in c.lower() for s in contains):
            return c
    return None


def read_master(path):
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        cols = reader.fieldnames or []
        code_col = find_column(cols, ['code','stock_code','ticker','종목코드','단축코드'], ['stock_code','종목코드'])
        group_col = find_column(cols, ['final_group','research_group'], ['final_group'])
        if not code_col or not group_col:
            raise ValueError(f'Master columns not recognized: {cols}; expected code and final_group. No files processed.')
        selected = set()
        group_counts = Counter()
        for r in reader:
            group = (r.get(group_col) or '').strip()
            group_counts[group] += 1
            if group == 'BASELINE_COMMON':
                code = (r.get(code_col) or '').strip().upper()
                if re.fullmatch(r'[0-9A-Z]{6}', code):
                    selected.add(code)
        if not selected:
            raise ValueError(f'No BASELINE_COMMON codes found; groups={dict(group_counts)}')
        return selected, code_col, group_col, group_counts


def quote_date_from_html(path):
    # Only the stock-specific accessibility <dl> is read; never infer quote date from filename.
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(path.read_bytes(), 'html.parser')
    for dt in soup.find_all('dt'):
        if dt.get_text(' ', strip=True) != '종목 시세 정보':
            continue
        dl = dt.find_parent('dl')
        if dl is None:
            continue
        txt = ' '.join(dd.get_text(' ', strip=True) for dd in dl.find_all('dd'))
        if '종목코드' not in txt or '현재가' not in txt:
            continue
        m = DATE_PATTERN.search(txt)
        if m:
            return '-'.join([m.group(1), m.group(2).zfill(2), m.group(3).zfill(2)])
    return ''


def classify(row, code, quote_date):
    flags = set(filter(None, (row.get('quality_flags') or '').split(';')))
    # step09a3 only accepts filename exactly equal to code. Fix *only* the
    # known name_code filename case, after verifying the embedded stock code.
    if row.get('code') != code:
        if {'INVALID_FILENAME_CODE','CODE_MISMATCH'} <= flags:
            flags -= {'INVALID_FILENAME_CODE','CODE_MISMATCH'}
        else:
            flags.add('CODE_MISMATCH')
    collection = row.get('date')
    if quote_date and quote_date != collection:
        flags.discard('QUOTE_DATE_MISMATCH')
        if flags:
            return 'REVIEW_OTHER_FLAGS', flags
        return 'STALE_COLLECTION_EXCLUDED', flags
    if not quote_date:
        return 'REVIEW_MISSING_QUOTE_DATE', flags
    flags.discard('QUOTE_DATE_MISMATCH')
    volume, close = row.get('volume'), row.get('close')
    if volume == 0 and all(row.get(k) == 0 for k in ('open','high','low')) and isinstance(close,(int,float)) and close > 0:
        flags.discard('OHLC_INCONSISTENT')
        if not flags:
            return 'ZERO_VOLUME_NO_TRADE', flags
    if flags:
        return 'REVIEW_OTHER_FLAGS', flags
    if not isinstance(volume, (int,float)) or volume <= 0 or not isinstance(close,(int,float)) or close <= 0:
        return 'REVIEW_PRICE_VOLUME', flags
    return 'TRADED_VALID', flags


def save_csv(path, rows, cols):
    with path.open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--source', type=Path, default=Path('/mnt/data/stock'))
    p.add_argument('--master', type=Path, default=DEFAULT_MASTER)
    p.add_argument('--parser', type=Path, default=Path.home()/'step09a3_validate_html_extraction.py')
    p.add_argument('--out-root', type=Path, default=Path.home()/'stock_analysis/step09b')
    p.add_argument('--per-date', type=int, default=60, help='Max matching baseline files per date, default 60')
    p.add_argument('--dates', nargs='+', default=list(DEFAULT_DATES))
    a = p.parse_args()
    if not 1 <= a.per_date <= 300:
        p.error('--per-date must be between 1 and 300')
    if not a.master.is_file():
        p.error('Master not found: '+str(a.master))
    if not a.parser.is_file():
        p.error('Parser not found: '+str(a.parser))
    selected, code_col, group_col, groups = read_master(a.master)
    spec = importlib.util.spec_from_file_location('step09a3_parser', a.parser)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rows = []
    scanned = Counter()
    for date in a.dates:
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date):
            p.error('Invalid date: '+date)
        folder = a.source / date
        if not folder.is_dir():
            p.error('Source date directory missing: '+str(folder))
        matched = 0
        for path in sorted(folder.glob('*.html')):
            scanned[date] += 1
            code = stock_code(path.stem)
            if code not in selected:
                continue
            parsed = module.parse_file(path)
            quote_date = quote_date_from_html(path)
            status, flags = classify(parsed, code, quote_date)
            rows.append({
                'collection_date': date, 'trading_date': quote_date,
                'code': code, 'name': parsed.get('name'), 'market': parsed.get('market'),
                'close': parsed.get('close'), 'previous_close': parsed.get('previous_close'),
                'open': parsed.get('open'), 'high': parsed.get('high'), 'low': parsed.get('low'),
                'volume': parsed.get('volume'), 'capture_time': parsed.get('capture_time'),
                'market_closed': parsed.get('market_closed'), 'research_status': status,
                'quality_flags': ';'.join(sorted(flags)), 'source_file': str(path),
                'unadjusted_prices': True,
            })
            matched += 1
            if matched >= a.per_date:
                break
    # Never silently discard same-code/date duplicates; mark them for review.
    keys = Counter((r['code'], r['trading_date']) for r in rows if r['trading_date'])
    for r in rows:
        if r['trading_date'] and keys[(r['code'],r['trading_date'])] > 1:
            r['research_status'] = 'REVIEW_DUPLICATE_CODE_TRADING_DATE'
    out = a.out_root / ('pilot_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    out.mkdir(parents=True, exist_ok=False)
    cols = ['collection_date','trading_date','code','name','market','close','previous_close','open','high','low','volume','capture_time','market_closed','research_status','quality_flags','source_file','unadjusted_prices']
    save_csv(out/'step09b1_all_records.csv', rows, cols)
    valid = sorted((r for r in rows if r['research_status']=='TRADED_VALID'), key=lambda r:(r['code'],r['trading_date']))
    save_csv(out/'step09b1_traded_timeseries.csv', valid, cols)
    save_csv(out/'step09b1_exceptions.csv', [r for r in rows if r['research_status']!='TRADED_VALID'], cols)
    by_date = defaultdict(Counter)
    for r in rows:
        by_date[r['collection_date']][r['research_status']] += 1
    summary = [{'date':date,'scanned_files':scanned[date], 'selected_baseline_files':sum(by_date[date].values()),
                'traded_valid':by_date[date]['TRADED_VALID'],
                'exceptions':sum(by_date[date].values())-by_date[date]['TRADED_VALID']} for date in a.dates]
    save_csv(out/'step09b1_by_date.csv', summary, ['date','scanned_files','selected_baseline_files','traded_valid','exceptions'])
    print('=== STEP 9-B-1 BASELINE TIMESERIES PILOT ===')
    print('Master:',a.master, '| group column:',group_col,'| code column:',code_col)
    print('Baseline codes:',len(selected),'| master groups:',dict(groups))
    print('Dates:',a.dates,'| cap per date:',a.per_date)
    print('Records:',len(rows),'| statuses:',dict(Counter(r['research_status'] for r in rows)))
    for s in summary: print(s)
    print('Output:',out)
    print('WARNING: Dates are a small sample, not continuous trading days. Do NOT calculate forward returns yet.')
    print('WARNING: Prices are unadjusted; corporate actions and historical-universe survivorship bias remain.')
    print('READ ONLY: Original HTML and previous outputs unchanged.')

if __name__=='__main__':
    main()
