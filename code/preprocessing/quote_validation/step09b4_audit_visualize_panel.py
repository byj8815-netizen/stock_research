#!/usr/bin/env python3
"""Step 9-B-4: audit and visualize the existing 9-B-3 pilot, read-only inputs.

No HTML is touched. No returns, volume-spike events, or corporate-action adjustments.
"""
import argparse
import csv
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

HOME = Path.home()
ROOT = HOME / 'stock_analysis' / 'step09b'


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, cols):
    with path.open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)


def number(v):
    try:
        return float(v) if v not in ('', None) else None
    except (TypeError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input-dir', type=Path, default=None, help='Existing continuous_... output directory')
    ap.add_argument('--out-root', type=Path, default=ROOT)
    ap.add_argument('--plot-codes', type=int, default=5)
    args = ap.parse_args()
    if not 1 <= args.plot_codes <= 10:
        ap.error('--plot-codes must be 1..10')
    if args.input_dir is None:
        choices = sorted(p for p in ROOT.glob('continuous_*') if (p/'step09b3_all_records.csv').is_file())
        if not choices:
            ap.error('No step09b3 continuous output found')
        args.input_dir = choices[-1]
    path = args.input_dir/'step09b3_all_records.csv'
    if not path.is_file():
        ap.error('Missing '+str(path))
    rows = read_csv(path)
    if not rows:
        ap.error('Input CSV is empty')
    dates = sorted({r['collection_date'] for r in rows})
    codes = sorted({r['code'] for r in rows})
    counts = Counter(r['research_status'] for r in rows)
    key_counts = Counter((r['code'], r['collection_date']) for r in rows)
    duplicated = sorted(k for k,v in key_counts.items() if v > 1)
    missing = [(c,d) for c in codes for d in dates if (c,d) not in key_counts]
    zero = [r for r in rows if r['research_status']=='ZERO_VOLUME_NO_TRADE' or r.get('zero_volume_no_trade','').lower()=='true']
    per_date = []
    for d in dates:
        rs = [r for r in rows if r['collection_date']==d]
        cc = Counter(r['research_status'] for r in rs)
        per_date.append({'collection_date':d,'total':len(rs),'traded_valid':cc['TRADED_VALID'],
                         'zero_volume_no_trade':cc['ZERO_VOLUME_NO_TRADE'],
                         'stale':cc['STALE_COLLECTION_EXCLUDED'],
                         'other':len(rs)-cc['TRADED_VALID']-cc['ZERO_VOLUME_NO_TRADE']-cc['STALE_COLLECTION_EXCLUDED']})
    by_code = defaultdict(list)
    for r in rows:
        by_code[r['code']].append(r)
    coverage = []
    for c in codes:
        rs = by_code[c]
        cc = Counter(r['research_status'] for r in rs)
        coverage.append({'code':c,'name':next((r['name'] for r in rs if r['name']),''),
                         'observations':len(rs),'traded_valid':cc['TRADED_VALID'],
                         'zero_volume_no_trade':cc['ZERO_VOLUME_NO_TRADE'],
                         'other':len(rs)-cc['TRADED_VALID']-cc['ZERO_VOLUME_NO_TRADE']})
    out = args.out_root / ('panel_audit_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    out.mkdir(parents=True, exist_ok=False)
    write_csv(out/'step09b4_status_by_date.csv',per_date,list(per_date[0]))
    write_csv(out/'step09b4_code_coverage.csv',coverage,list(coverage[0]))
    write_csv(out/'step09b4_zero_volume_cases.csv',zero,list(rows[0]))
    write_csv(out/'step09b4_missing_pairs.csv',[{'code':c,'collection_date':d} for c,d in missing],['code','collection_date'])
    write_csv(out/'step09b4_duplicate_pairs.csv',[{'code':c,'collection_date':d,'count':key_counts[(c,d)]} for c,d in duplicated],['code','collection_date','count'])
    plt.figure(figsize=(11,4.8))
    xs = list(range(len(dates)))
    plt.bar(xs,[r['traded_valid'] for r in per_date],label='Traded valid')
    plt.bar(xs,[r['zero_volume_no_trade'] for r in per_date],bottom=[r['traded_valid'] for r in per_date],label='Zero volume')
    plt.xticks(xs,[d[5:] for d in dates],rotation=45,ha='right')
    plt.ylabel('HTML observations')
    plt.title('Pilot panel: daily data quality')
    plt.legend()
    plt.tight_layout()
    plt.savefig(out/'step09b4_daily_quality.png',dpi=160)
    plt.close()
    # Plot close and volume in separate panels/files, retaining zeros and gaps.
    selected = sorted(codes, key=lambda c:(-sum(r['research_status']=='TRADED_VALID' for r in by_code[c]),c))[:args.plot_codes]
    plotrows = []
    for c in selected:
        for r in sorted(by_code[c],key=lambda x:x['collection_date']):
            plotrows.append({'code':c,'collection_date':r['collection_date'],
                             'close':r['close'],'volume':r['volume'],'research_status':r['research_status']})
    write_csv(out/'step09b4_plot_data.csv',plotrows,['code','collection_date','close','volume','research_status'])
    for field, ylabel, suffix in [('close','Unadjusted closing price','close'),('volume','Shares traded','volume')]:
        plt.figure(figsize=(11,5.3))
        for c in selected:
            rs = sorted(by_code[c],key=lambda r:r['collection_date'])
            vals = [number(r[field]) if r['research_status'] in ('TRADED_VALID','ZERO_VOLUME_NO_TRADE') else None for r in rs]
            # Independent units/scales per stock: normalize to first nonzero valid value for legibility.
            base = next((v for v in vals if v is not None and v>0),None)
            if base is None: continue
            normalized = [v/base*100 if v is not None else float('nan') for v in vals]
            plt.plot([r['collection_date'][5:] for r in rs],normalized,marker='.',label=c)
        plt.xticks(rotation=45,ha='right')
        plt.ylabel('Index (first positive observation = 100)')
        plt.title(f'Pilot panel: {ylabel} (normalized, descriptive only)')
        plt.legend(title='Code',fontsize=8)
        plt.tight_layout()
        plt.savefig(out/f'step09b4_sample_{suffix}_index.png',dpi=160)
        plt.close()
    print('=== STEP 9-B-4 PANEL AUDIT AND VISUALIZATION ===')
    print('Input:',path)
    print('Dates:',len(dates),'| Cohort codes:',len(codes),'| Records:',len(rows))
    print('Statuses:',dict(counts))
    print('Missing code/date pairs:',len(missing),'| Duplicate code/date pairs:',len(duplicated))
    print('Zero-volume cases:',len(zero))
    for r in zero[:20]:
        print('ZERO',r['collection_date'],r['code'],r['name'],'close=',r['close'],'volume=',r['volume'])
    print('Plot codes:',selected)
    print('Output:',out)
    print('NOTE: Charts are descriptive; volume index is NOT a volume-spike signal.')
    print('NOTE: No future returns computed. Corporate actions and survivorship bias not resolved.')
    print('READ ONLY: Source HTML and prior outputs unchanged.')

if __name__=='__main__':
    main()
