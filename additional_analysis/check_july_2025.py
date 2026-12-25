#!/usr/bin/env python3
"""Read-only July 2025 audit. Run on the school server with Python 3."""
import csv
import re
from collections import Counter
from pathlib import Path
from datetime import date, timedelta
from html import unescape

src = Path('/mnt/data/stock')
home = Path.home() / 'stock_analysis'
base = home / 'full_volume_research/volume_recovery_analysis_kph9z2kz/krx_volume'
dates = [(date(2025, 7, 1) + timedelta(days=i)).isoformat() for i in range(32)]
if not src.is_dir():
    raise SystemExit('Cannot access /mnt/data/stock. Check server and mount.')
print('Source:', src)
print('Date | HTML files | quote dates in up to 7 samples | daily CSV bytes')
for day in dates:
    folder = src / day
    shard = base / 'daily_shards' / (day + '.csv')
    size = shard.stat().st_size if shard.is_file() else '-'
    try:
        files = sorted(f for f in folder.iterdir() if f.suffix.lower() == '.html' and f.is_file())
    except FileNotFoundError:
        print(day, 'NO_FOLDER', '-', size, sep=' | ')
        continue
    except OSError as err:
        print(day, 'READ_ERROR', err)
        continue
    counts = Counter()
    for i in sorted({j * (len(files)-1) // 6 for j in range(7) if files}):
        try:
            raw = files[i].read_bytes()
            text = raw.decode('utf-8', 'ignore')
            if '종목 시세 정보' not in text:
                text = raw.decode('cp949', 'ignore')
            text = ' '.join(unescape(re.sub('<[^>]*>', ' ', text)).split())
            part = text.partition('종목 시세 정보')[2][:350]
            m = re.search(r'(20\d\d)년\s*(\d+)월\s*(\d+)일', part)
            counts['%04d-%02d-%02d' % tuple(map(int, m.groups())) if m else 'UNKNOWN'] += 1
        except OSError:
            counts['READ_ERROR'] += 1
    print(day, len(files), dict(counts), size, sep=' | ')

target = base / 'collection_quality.csv'
paths = [target] if target.is_file() else sorted((home / 'full_volume_research').rglob('collection_quality.csv'))
if target not in paths:
    print('Expected calendar unavailable. Other calendars below are candidates only.')
if not paths:
    print('No collection_quality.csv found under full_volume_research.')
for path in paths:
    print('Calendar:', path)
    with path.open(encoding='utf-8-sig', newline='') as f:
        rows = csv.DictReader(f)
        print('Fields:', rows.fieldnames)
        seen = set()
        for row in rows:
            day = (row.get('date') or row.get('collection_date') or row.get('') or '')[:10]
            if day in dates:
                seen.add(day)
                print(day, 'usable=', row.get('usable', '?'), {k:v for k,v in row.items() if k and k not in ('date','usable') and v and not k.endswith('path')})
        print('Dates with rows:', len(seen), 'of 32 calendar dates incl. weekends')
