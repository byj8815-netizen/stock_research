#!/usr/bin/env python3
"""Step 9-B-2: inspect 9-B-1 pilot exceptions and duplicate risks (read-only)."""
import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path.home() / 'stock_analysis/step09b'

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--pilot', type=Path, help='Specific step09b/pilot_* output directory; default newest')
    p.add_argument('--show', type=int, default=12)
    a = p.parse_args()
    pilots = sorted(x for x in ROOT.glob('pilot_*') if (x/'step09b1_all_records.csv').is_file())
    folder = a.pilot or (pilots[-1] if pilots else None)
    if folder is None:
        p.error('No 9-B-1 pilot found')
    src = folder / 'step09b1_all_records.csv'
    with src.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    print('=== STEP 9-B-2 PILOT EXCEPTION AUDIT ===')
    print('Source:', src)
    print('Rows:', len(rows))
    print('Statuses:', dict(Counter(r['research_status'] for r in rows)))
    print('\n=== REVIEW / UNEXPECTED RECORDS ===')
    flagged = [r for r in rows if r['research_status'].startswith('REVIEW')]
    for r in flagged[:a.show]:
        print({k:r.get(k) for k in ['collection_date','trading_date','code','name','market','close','previous_close','open','high','low','volume','market_closed','research_status','quality_flags','source_file']})
    if not flagged:
        print('None')
    print('\n=== ZERO-VOLUME RECORDS ===')
    for r in [r for r in rows if r['research_status']=='ZERO_VOLUME_NO_TRADE'][:a.show]:
        print({k:r.get(k) for k in ['collection_date','trading_date','code','name','close','open','high','low','volume','source_file']})
    print('\n=== STALE QUOTE DATE PAIRS ===')
    pairs = Counter((r['collection_date'],r['trading_date']) for r in rows if r['research_status']=='STALE_COLLECTION_EXCLUDED')
    for (collection, trading), n in sorted(pairs.items()):
        print(f'{collection} -> {trading}: {n} files')
    print('\n=== SAME CODE + TRADING DATE GROUPS ===')
    groups = defaultdict(list)
    for r in rows:
        if r['trading_date']:
            groups[(r['code'],r['trading_date'])].append(r)
    duplicates = [(key, val) for key,val in groups.items() if len(val)>1]
    print('Duplicate keys:',len(duplicates))
    for key, vals in duplicates[:a.show]:
        print(key, [(v['collection_date'],v['research_status'],v['close'],v['volume']) for v in vals])
    print('\nREAD ONLY: No files written or changed.')

if __name__=='__main__':
    main()
