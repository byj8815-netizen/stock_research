#!/usr/bin/env python3
"""Step 9-C-1: bounded, read-only expanded collection-date panel pilot.

Requires step09a3_validate_html_extraction.py and step09b1_build_small_timeseries.py
in the user's home directory. Never modifies source HTML or prior outputs.
"""
import argparse
import csv
import importlib.util
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

HOME = Path.home()

def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def write_csv(path, rows, cols):
    with path.open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore')
        w.writeheader(); w.writerows(rows)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--source', type=Path, default=Path('/mnt/data/stock'))
    ap.add_argument('--master', type=Path, default=HOME/'stock_analysis/step08g_final/step08g4_master_universe.csv')
    ap.add_argument('--parser', type=Path, default=HOME/'step09a3_validate_html_extraction.py')
    ap.add_argument('--helper', type=Path, default=HOME/'step09b1_build_small_timeseries.py')
    ap.add_argument('--out-root', type=Path, default=HOME/'stock_analysis/step09b')
    ap.add_argument('--start', default='2024-10-21', help='Start collection date YYYY-MM-DD')
    ap.add_argument('--date-count', type=int, default=60, help='Consecutive available collection folders, max 80')
    ap.add_argument('--codes', type=int, default=60, help='Fixed baseline code cohort, max 100')
    args = ap.parse_args()
    if not 1 <= args.date_count <= 80 or not 1 <= args.codes <= 100:
        ap.error('date-count must be 1..80 and codes must be 1..100')
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', args.start):
        ap.error('start must be YYYY-MM-DD')
    for p in (args.source, args.master, args.parser, args.helper):
        if not p.exists(): ap.error('Missing: '+str(p))
    h = load_module(args.helper, 'step09b1_helper')
    parser = load_module(args.parser, 'step09a3_parser')
    baseline, _, _, _ = h.read_master(args.master)
    dirs = sorted(p for p in args.source.iterdir() if p.is_dir() and re.fullmatch(r'\d{4}-\d{2}-\d{2}',p.name) and p.name >= args.start)
    dirs = dirs[:args.date_count]
    if not dirs: ap.error('No date folders found')
    # Cohort is fixed once from the first folder; avoids comparing changing first-N files each day.
    cohort = []
    for p in sorted(dirs[0].glob('*.html')):
        code = h.stock_code(p.stem)
        if code in baseline and code not in cohort:
            cohort.append(code)
        if len(cohort) >= args.codes: break
    if not cohort: ap.error('No baseline codes in first folder')
    cohort_set = set(cohort)
    records = []
    scanned = Counter()
    for d in dirs:
        for p in sorted(d.glob('*.html')):
            scanned[d.name] += 1
            code = h.stock_code(p.stem)
            if code not in cohort_set: continue
            parsed = parser.parse_file(p)
            trading_date = h.quote_date_from_html(p)
            status, flags = h.classify(parsed, code, trading_date)
            # A stale collection can also contain a zero-volume OHLC anomaly.
            zero_trade = (parsed.get('volume') == 0 and all(parsed.get(k) == 0 for k in ('open','high','low'))
                          and isinstance(parsed.get('close'),(int,float)) and parsed['close'] > 0)
            stale = bool(trading_date and trading_date != d.name)
            if stale and zero_trade and flags == {'OHLC_INCONSISTENT'}:
                flags = set()
                status = 'STALE_COLLECTION_EXCLUDED'
            elif stale and not flags:
                status = 'STALE_COLLECTION_EXCLUDED'
            records.append(dict(collection_date=d.name, trading_date=trading_date, code=code,
                name=parsed.get('name'), market=parsed.get('market'), close=parsed.get('close'),
                previous_close=parsed.get('previous_close'), open=parsed.get('open'),
                high=parsed.get('high'), low=parsed.get('low'), volume=parsed.get('volume'),
                market_closed=parsed.get('market_closed'), research_status=status,
                stale_collection=stale, zero_volume_no_trade=zero_trade,
                quality_flags=';'.join(sorted(flags)), source_file=str(p)))
    # Do not choose winners for duplicate code/trading-date keys; quarantine all duplicate rows.
    key_count = Counter((r['code'],r['trading_date']) for r in records if r['trading_date'] and not r['stale_collection'])
    for r in records:
        if not r['stale_collection'] and r['trading_date'] and key_count[(r['code'],r['trading_date'])] > 1:
            r['research_status'] = 'REVIEW_DUPLICATE_CODE_TRADING_DATE'
    cols = ['collection_date','trading_date','code','name','market','close','previous_close','open','high','low',
            'volume','market_closed','research_status','stale_collection','zero_volume_no_trade','quality_flags','source_file']
    out = args.out_root / ('expanded_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    out.mkdir(parents=True, exist_ok=False)
    write_csv(out/'step09c1_all_records.csv', records, cols)
    valid = sorted((r for r in records if r['research_status']=='TRADED_VALID'), key=lambda r:(r['code'],r['trading_date']))
    write_csv(out/'step09c1_traded_panel.csv', valid, cols)
    write_csv(out/'step09c1_exceptions.csv', [r for r in records if r['research_status']!='TRADED_VALID'], cols)
    date_counts = defaultdict(Counter)
    for r in records: date_counts[r['collection_date']][r['research_status']] += 1
    daily = []
    for d in dirs:
        c = date_counts[d.name]
        daily.append(dict(collection_date=d.name, files_scanned=scanned[d.name], cohort_codes=len(cohort),
                          observed_codes=sum(c.values()), traded_valid=c['TRADED_VALID'],
                          stale=c['STALE_COLLECTION_EXCLUDED'], zero_volume=c['ZERO_VOLUME_NO_TRADE'],
                          other_review=sum(v for k,v in c.items() if k not in ('TRADED_VALID','STALE_COLLECTION_EXCLUDED','ZERO_VOLUME_NO_TRADE'))))
    write_csv(out/'step09c1_by_date.csv', daily, list(daily[0]))
    coverage = []
    for code in cohort:
        subset = [r for r in records if r['code']==code]
        coverage.append(dict(code=code, dates_observed=len(set(r['collection_date'] for r in subset)),
                             traded_valid=sum(r['research_status']=='TRADED_VALID' for r in subset),
                             stale=sum(r['stale_collection'] for r in subset),
                             zero_volume=sum(r['zero_volume_no_trade'] and not r['stale_collection'] for r in subset)))
    write_csv(out/'step09c1_cohort_coverage.csv', coverage, list(coverage[0]))
    print('=== STEP 9-C-1 EXPANDED COLLECTION WINDOW ===')
    print('Collection dates:', [d.name for d in dirs])
    print('Fixed baseline cohort:', len(cohort), '| records:',len(records))
    print('Statuses:',dict(Counter(r['research_status'] for r in records)))
    print('Missing cohort/date combinations:',len(cohort)*len(dirs)-len(set((r['code'],r['collection_date']) for r in records)))
    for x in daily: print(x)
    print('Output:',out)
    print('Total date folders:',len(dirs),'| expected cohort/date slots:',len(cohort)*len(dirs))
    print('Status totals:',dict(Counter(r['research_status'] for r in records)))
    print('ZERO-VOLUME CODES:',dict(Counter(r['code'] for r in records if r['zero_volume_no_trade'])))
    print('IMPORTANT: No volume-spike events or forward returns calculated yet.')
    print('CAUTION: Collection folders are not a verified trading calendar; no forward returns calculated.')
    print('CAUTION: Prices are unadjusted; baseline universe has survivorship bias.')
    print('READ ONLY: Source HTML and all previous outputs unchanged.')

if __name__=='__main__': main()
