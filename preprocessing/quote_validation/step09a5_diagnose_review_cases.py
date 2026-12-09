#!/usr/bin/env python3
"""Step 9-A-5: diagnose multi-date REVIEW rows without changing source files."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from bs4 import BeautifulSoup

ROOT = Path('/mnt/data/stock')
BASE = Path.home() / 'stock_analysis' / 'step09a'

def latest_samples():
    candidates = sorted(BASE.glob('multidate_*/step09a4_samples.csv'))
    if not candidates:
        raise FileNotFoundError('No step09a4_samples.csv found under ' + str(BASE))
    return candidates[-1]

def get(row, *names):
    for name in names:
        if name in row and row[name] not in (None, ''):
            return str(row[name])
    return ''

def candidate_path(row):
    supplied = get(row, 'path', 'file_path', 'filepath', 'html_path', 'source_path')
    if supplied:
        p = Path(supplied)
        if p.is_file() and p.is_relative_to(ROOT):
            return p
    date = get(row, 'date', 'folder_date', 'trade_date')
    code = get(row, 'code', 'filename_code', 'file_code', 'stock_code')
    if date and code:
        p = ROOT / date / (code if code.endswith('.html') else code + '.html')
        if p.is_file():
            return p
    return None

def diagnose(path):
    soup = BeautifulSoup(path.read_bytes(), 'html.parser')
    dt = soup.find('dt', string=lambda s: bool(s and '종목 시세 정보' in s))
    parts = []
    if dt:
        dl = dt.find_parent('dl')
        if dl:
            parts = [dd.get_text(' ', strip=True) for dd in dl.find_all('dd')]
    return {'title': soup.title.get_text(' ', strip=True) if soup.title else '',
            'quote_dd': parts[:14],
            'table0': [tr.get_text(' ', strip=True)[:180] for tr in soup.find_all('table')[0].find_all('tr')[:2]] if soup.find('table') else []}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--samples', type=Path, default=None)
    ap.add_argument('--limit', type=int, default=12)
    args = ap.parse_args()
    path = args.samples or latest_samples()
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        columns = reader.fieldnames or []
    print('=== STEP 9-A-5 READ-ONLY DIAGNOSTICS ===')
    print('Source:', path)
    print('Columns:', columns)
    review = [r for r in rows if 'REVIEW' in get(r, 'status', 'quality_status', 'result').upper()]
    print('Total rows:', len(rows), '| REVIEW:', len(review))
    by_date = defaultdict(Counter)
    for r in review:
        date = get(r, 'date', 'folder_date', 'trade_date') or '(date missing)'
        flags = get(r, 'flags', 'quality_flags', 'flag', 'errors') or '(flags missing)'
        for flag in flags.replace('|', ',').replace(';', ',').split(','):
            by_date[date][flag.strip()] += 1
    print('\n=== REVIEW FLAGS BY DATE ===')
    for date, counts in sorted(by_date.items()):
        print(date, dict(counts))
    print('\n=== REVIEW ROWS (UP TO LIMIT) ===')
    for i, row in enumerate(review[:args.limit], 1):
        p = candidate_path(row)
        print('\n--- REVIEW', i, '---')
        print('CSV:', json.dumps(row, ensure_ascii=False))
        print('Source file:', p if p else 'not resolved (no source file opened)')
        if p:
            try:
                print('HTML:', json.dumps(diagnose(p), ensure_ascii=False))
            except Exception as exc:
                print('HTML_DIAGNOSTIC_ERROR:', type(exc).__name__, str(exc))
    print('\nREAD ONLY: No source or analysis files were modified.')

if __name__ == '__main__':
    main()
