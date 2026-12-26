#!/usr/bin/env python3
"""9-A-4: read-only, multi-date validation of the tested 9-A-3 parser.

Requires step09a3_validate_html_extraction.py in the same directory.
Writes only to a NEW timestamped directory in ~/stock_analysis/step09a/.
"""
import argparse
import csv
import importlib.util
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


def load_parser(path):
    spec = importlib.util.spec_from_file_location('step09a3_parser', path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f'Cannot load parser: {path}')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, 'parse_file') or not hasattr(mod, 'FIELDS'):
        raise RuntimeError('Parser must define parse_file() and FIELDS')
    return mod


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source', type=Path, default=Path('/mnt/data/stock'))
    ap.add_argument('--parser', type=Path, default=Path(__file__).with_name('step09a3_validate_html_extraction.py'))
    ap.add_argument('--dates', type=int, default=7)
    ap.add_argument('--per-date', type=int, default=20)
    ap.add_argument('--anchor', default='2024-10-24')
    ap.add_argument('--out-root', type=Path, default=Path.home()/'stock_analysis'/'step09a')
    args = ap.parse_args()
    if not (2 <= args.dates <= 30 and 1 <= args.per_date <= 100):
        ap.error('Require 2<=dates<=30 and 1<=per-date<=100')
    if not args.source.is_dir() or not args.parser.is_file():
        ap.error('Source directory or parser script missing')
    if args.out_root.resolve().is_relative_to(args.source.resolve()):
        ap.error('Output must not be inside the original source directory')

    parser = load_parser(args.parser)
    date_dirs = sorted(p for p in args.source.iterdir()
                       if p.is_dir() and len(p.name) == 10 and p.name[4] == '-' and p.name[7] == '-'
                       and any(p.glob('*.html')))
    if not date_dirs:
        ap.error('No date directories with HTML files found')
    # Deterministic coverage from early through late collection periods.
    n = min(args.dates, len(date_dirs))
    selected = [date_dirs[round(i * (len(date_dirs)-1) / (n-1))] for i in range(n)]
    anchor = args.source / args.anchor
    if anchor in date_dirs and anchor not in selected:
        selected.append(anchor)
    selected = sorted(set(selected))

    rows = []
    for directory in selected:
        files = sorted(directory.glob('*.html'))
        chosen = files[:args.per_date]
        # Include previously verified 092300 on anchor date, even if not in first 20.
        anchor_file = directory / '092300.html'
        if directory.name == args.anchor and anchor_file.is_file() and anchor_file not in chosen:
            chosen = [anchor_file] + chosen[:max(0,args.per_date-1)]
        for path in chosen:
            rows.append(parser.parse_file(path))

    run_dir = args.out_root / ('multidate_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    run_dir.mkdir(parents=True, exist_ok=False)
    with (run_dir/'step09a4_samples.csv').open('w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=parser.FIELDS)
        writer.writeheader(); writer.writerows(rows)

    by_date = defaultdict(Counter)
    flag_counts = Counter()
    for row in rows:
        by_date[row['date']][row['quality_status']] += 1
        for flag in filter(None, row['quality_flags'].split(';')):
            flag_counts[flag] += 1
    date_summary = []
    for date, counts in sorted(by_date.items()):
        total = sum(counts.values())
        date_summary.append({'date':date,'files':total,'pass':counts['PASS'],
                             'review':counts['REVIEW'],'pass_rate':round(counts['PASS']/total,4)})
    with (run_dir/'step09a4_by_date.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=['date','files','pass','review','pass_rate'])
        w.writeheader();w.writerows(date_summary)
    with (run_dir/'step09a4_flags.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(['flag','count']);w.writerows(flag_counts.most_common())
    with (run_dir/'step09a4_review_cases.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=parser.FIELDS);w.writeheader()
        w.writerows(r for r in rows if r['quality_status'] != 'PASS')

    # A simple dated quality chart and its underlying CSV are saved together.
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(10,4.5))
        ax.bar([x['date'] for x in date_summary], [x['pass_rate']*100 for x in date_summary])
        ax.set_ylim(0, 105); ax.set_ylabel('PASS rate (%)')
        ax.set_title('9-A-4 HTML extraction quality by collection date')
        ax.tick_params(axis='x', rotation=45)
        fig.tight_layout()
        fig.savefig(run_dir/'step09a4_pass_rate_by_date.png',dpi=160)
        plt.close(fig)
    except ImportError:
        print('Matplotlib unavailable: PNG skipped; CSV retained.')

    total=len(rows); passed=sum(r['quality_status']=='PASS' for r in rows)
    print('=== STEP 9-A-4 MULTI-DATE VALIDATION ===')
    print(f'Dates: {len(selected)} | Files: {total} | PASS: {passed} | REVIEW: {total-passed}')
    for x in date_summary:
        print(f"{x['date']} files={x['files']} PASS={x['pass']} REVIEW={x['review']} rate={x['pass_rate']:.1%}")
    print('Flags:', dict(flag_counts))
    print('Output:',run_dir)
    print('READ ONLY: source HTML and prior analysis outputs were not modified.')
    print('CAUTION: This validates parsing only; it does not validate corporate-action adjustments.')

if __name__=='__main__':
    main()
