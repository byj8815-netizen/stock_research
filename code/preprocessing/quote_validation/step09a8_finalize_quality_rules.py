#!/usr/bin/env python3
"""Step 9-A-8: classify validated pilot rows without changing source data.

Only reads step09a6_revalidated_samples.csv and writes a fresh timestamped
folder under ~/stock_analysis/step09a.  No automatic holiday calendar assumptions.
"""
import argparse
import csv
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

DEFAULT = Path.home()/'stock_analysis/step09a/revalidation_20261114_221801_433239/step09a6_revalidated_samples.csv'


def integer(value):
    try:
        return int(float(str(value).replace(',', '')))
    except (ValueError, TypeError):
        return None


def classify(r):
    flags = set(filter(None, (r.get('quality_flags') or '').split(';')))
    collection = r.get('date', '')
    trading = r.get('html_quote_date', '')
    volume = integer(r.get('volume'))
    close = integer(r.get('close'))
    ohl = [integer(r.get(x)) for x in ('open','high','low')]
    if not trading:
        return 'REVIEW_MISSING_QUOTE_DATE', False, 'No HTML quote date'
    if trading != collection:
        return 'STALE_COLLECTION_EXCLUDED', False, 'Quote date differs from collection date; do not count as new observation'
    if volume == 0 and ohl == [0,0,0] and close is not None and close > 0:
        remaining = flags - {'OHLC_INCONSISTENT'}
        if remaining:
            return 'REVIEW_OTHER_FLAGS', False, ';'.join(sorted(remaining))
        return 'ZERO_VOLUME_NO_TRADE', False, 'Retain last quoted close for audit; exclude from volume-spike events'
    if flags:
        return 'REVIEW_OTHER_FLAGS', False, ';'.join(sorted(flags))
    if volume is None or close is None or close <= 0:
        return 'REVIEW_MISSING_PRICE_VOLUME', False, 'Missing/invalid close or volume'
    return 'TRADED_VALID', True, 'Eligible as raw unadjusted price/volume observation'


def write(path, rows, columns):
    with path.open('x', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', type=Path, default=DEFAULT)
    ap.add_argument('--out-root', type=Path, default=Path.home()/'stock_analysis/step09a')
    args = ap.parse_args()
    if not args.input.is_file():
        ap.error(f'Missing input: {args.input}')
    with args.input.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    if not rows:
        ap.error('Input CSV is empty')
    result = []
    for r in rows:
        x = dict(r)
        x['collection_date'] = x.get('date','')
        x['trading_date'] = x.get('html_quote_date','')
        x['research_status'], eligible, x['research_note'] = classify(x)
        x['eligible_volume_spike'] = int(eligible)
        result.append(x)
    output = args.out_root / ('final_quality_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    output.mkdir(parents=True, exist_ok=False)
    cols = list(dict.fromkeys(list(result[0]) + ['collection_date','trading_date','research_status','eligible_volume_spike','research_note']))
    write(output/'step09a8_classified_samples.csv', result, cols)
    write(output/'step09a8_event_eligible.csv', [r for r in result if r['eligible_volume_spike']], cols)
    write(output/'step09a8_exceptions.csv', [r for r in result if not r['eligible_volume_spike']], cols)
    counts = Counter(r['research_status'] for r in result)
    write(output/'step09a8_status_summary.csv', [{'status':k,'count':v} for k,v in sorted(counts.items())], ['status','count'])
    bydate = defaultdict(Counter)
    for r in result:
        bydate[r['collection_date']][r['research_status']] += 1
    print('=== STEP 9-A-8 FINAL QUALITY RULES (PILOT ONLY) ===')
    print('Total:', len(result), '| Event eligible:', sum(int(r['eligible_volume_spike']) for r in result))
    print('Statuses:', dict(counts))
    for d, c in sorted(bydate.items()):
        print(d, dict(c))
    print('Output:', output)
    print('NOTE: Zero-volume records are preserved for audit, not treated as volume spikes.')
    print('NOTE: Historical trading suspensions and corporate actions require separate verification.')
    print('READ ONLY: No HTML or previous analysis files were modified.')

if __name__ == '__main__':
    main()
