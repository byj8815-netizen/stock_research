#!/usr/bin/env python3
"""Read-only stock collection audit. Python 3.8+, standard library only."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import date, datetime
import gzip
from html.parser import HTMLParser
import math
import os
from pathlib import Path
import re
from statistics import median
import sys
import tempfile


TARGETS = '2024-09-04 2024-09-11 2024-10-15 2024-10-18 2024-11-21 2024-11-22 2025-08-08'.split()
STALE = set(('2024-08-15 2024-09-16 2024-09-17 2024-09-18 2024-10-01 '
             '2024-10-03 2024-10-09 2024-12-25 2024-12-31 2025-01-01 '
             '2025-01-27 2025-01-28 2025-01-29 2025-01-30 2025-03-03 '
             '2025-05-01 2025-05-05 2025-05-06 2025-06-03 2025-06-06').split())
DATE = re.compile(r'(?<!\d)(20\d{2})[-_./]?(\d{2})[-_./]?(\d{2})(?!\d)')
CODE = re.compile(r'(?<![A-Za-z0-9])A?([0-9][0-9A-Z]{5})(?![A-Za-z0-9])')
ALIASES = {
    'code': 'code stock_code ticker symbol item_code 종목코드 단축코드',
    'name': 'name stock_name item_name 종목명',
    'day': 'trade_date trading_date quote_date price_date actual_date data_date 실제거래일 거래일',
    'close': 'close close_price closing_price 종가 현재가',
    'volume': 'volume trade_volume trading_volume 거래량',
    'status': 'status parse_status row_status 상태',
    'stale': 'is_stale stale stale_only',
    'listed': 'listed_from listing_date 상장일',
    'delisted': 'delisted_from delisting_date 상장폐지일',
}
GOOD = {'', 'ok', 'success', 'valid', 'normal', 'parsed', '정상', 'traded_valid'}
ACCEPTED = {'valid', 'unverified_valid', 'zero_volume_no_trade'}
MARKERS = {
    'market_cap': r'시가\s*총액|market\s*cap',
    'industry': r'동일\s*업종|업종\s*분류|산업\s*분류',
    'price_volume': r'거래량|종가',
    'operating_margin': r'영업\s*이익률',
    'earnings_release': r'실적\s*발표|공시\s*일자',
    'estimates': r'컨센서스|실적\s*추정|추정\s*실적|consensus|\(E\)',
    'debt_ratio': r'부채\s*비율',
    'pbr': r'\bPBR\b|주가\s*순자산\s*비율',
}
SUMMARY = ['date', 'shard_paths', 'shard_issue', 'previous', 'next',
           'previous_valid', 'next_valid', 'valid', 'unverified_valid', 'raw_files',
           'candidate_count', 'missing_raw_file', 'raw_present_shard_missing',
           'shard_unavailable', 'trading_suspension_status', 'stale_trade_date',
           'trade_date_mismatch', 'parse_or_status_issue', 'raw_parse_or_status_issue',
           'possible_listing_boundary', 'confirmed_non_listing', 'review_raw_only',
           'raw_unreadable', 'raw_coverage_uncertain', 'raw_unattributed_files', 'raw_scan_errors',
           'zero_volume_no_trade']
CANDIDATES = ['date', 'code', 'name', 'classification', 'action', 'previous', 'next',
              'in_previous', 'in_next', 'shard_row_issues', 'row_status', 'trade_date',
              'raw_paths', 'raw_evidence', 'listed_from', 'delisted_from']


def dates(value):
    for match in DATE.finditer(value):
        try:
            yield date(*map(int, match.groups())).isoformat()
        except ValueError:
            continue


def normalize_code(value):
    value = value.strip().upper()
    if re.fullmatch(r'A[0-9A-Z]{6}', value):
        value = value[1:]
    if re.fullmatch(r'\d{1,6}(?:\.0+)?', value):
        return value.split('.')[0].zfill(6)
    return value if CODE.fullmatch(value) else ''


def open_input(path):
    opener = gzip.open if path.suffix.lower() == '.gz' else open
    return opener(path, 'rb')


def csv_rows(path):
    with open_input(path) as source:
        content = source.read()
    try:
        content = content.decode('utf-8-sig')
    except UnicodeDecodeError:
        content = content.decode('cp949')
    delimiter = '\t' if '.tsv' in path.name.lower() else ','
    reader = csv.DictReader(content.splitlines(keepends=True), delimiter=delimiter, strict=True)
    fields = {key.strip().lower(): key for key in (reader.fieldnames or [])}
    columns = {}
    for key, aliases in ALIASES.items():
        columns[key] = next((fields[a] for a in aliases.split() if a in fields), None)
    return columns, reader


def get(row, columns, key):
    return (row.get(columns[key]) or '').strip()


def numeric(value, minimum):
    try:
        number = float(value.replace(',', ''))
        return math.isfinite(number) and number >= minimum
    except ValueError:
        return False


def read_day(paths, day):
    rows = defaultdict(list)
    errors = []
    for path in paths:
        try:
            columns, reader = csv_rows(path)
            if not all(columns[key] for key in ('code', 'close', 'volume')):
                raise ValueError('required headers: code, close, volume')
            for row in reader:
                code = normalize_code(get(row, columns, 'code'))
                if not code:
                    raise ValueError('invalid stock code on line {}'.format(reader.line_num))
                name, status = (get(row, columns, key) for key in ('name', 'status'))
                displayed = get(row, columns, 'day')
                trade_day = next(dates(displayed), '')
                if re.search(r'거래정지|매매정지|suspend|trading.halt', status, re.I):
                    issue = 'trading_suspension_status'
                elif get(row, columns, 'stale').lower() in {'1', 'true', 'yes'} or (trade_day and trade_day < day):
                    issue = 'stale_trade_date'
                elif displayed and trade_day != day:
                    issue = 'trade_date_mismatch'
                elif status.lower() == 'zero_volume_no_trade' and trade_day == day and (
                        numeric(get(row, columns, 'volume'), 0)
                        and float(get(row, columns, 'volume').replace(',', '')) == 0):
                    issue = 'zero_volume_no_trade'
                elif (status.lower() not in GOOD or not numeric(get(row, columns, 'close'), 0.000001)
                      or not numeric(get(row, columns, 'volume'), 0)):
                    issue = 'parse_or_status_issue'
                else:
                    issue = 'valid' if trade_day else 'unverified_valid'
                rows[code].append((issue, name, status, trade_day))
        except (OSError, EOFError, ValueError, csv.Error) as exc:
            errors.append('{}: {}'.format(path, exc))
    return rows, errors


def inventory(root, wanted=None):
    found = defaultdict(list)
    errors = []
    if not root.is_dir():
        return found, ['unavailable: {}'.format(root)]
    for parent, _, files in os.walk(root, onerror=lambda exc: errors.append(str(exc))):
        for filename in sorted(files):
            path = Path(parent) / filename
            suffix = filename.lower()
            extensions = ('.csv', '.csv.gz', '.tsv', '.tsv.gz') if wanted is None else (
                '.html', '.htm', '.html.gz', '.htm.gz')
            if not suffix.endswith(extensions):
                continue
            parts = path.relative_to(root).parts
            day = next(dates('/'.join(reversed(parts))), None)
            if day is None:
                day = next(dates('/'.join(parts)), None)
            if day and (wanted is None or day in wanted):
                found[day].append(path)
    return found, errors


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hidden = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {'script', 'style'}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {'script', 'style'}:
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data.strip())


def inspect_html(path):
    try:
        with open_input(path) as source:
            content = source.read(4_000_001)
        if not content:
            return 'empty', ''
        truncated = len(content) > 4_000_000
        content = content[:4_000_000]
        try:
            html = content.decode('utf-8-sig')
        except UnicodeDecodeError:
            html = content.decode('cp949', errors='replace')
        parser = VisibleText()
        parser.feed(html)
        parser.close()
        visible = ' '.join(parser.parts).strip()
        if not visible:
            return 'no_visible_text', ''
        if re.search(r'^(?:\s|<[^>]+>)*(?:403 Forbidden|404 Not Found|503 Service Unavailable)', html, re.I) or re.search(
                r'접근이 차단|서비스 이용이 제한|페이지를 찾을 수 없|요청하신 페이지가 없|\bcaptcha\b', visible[:1500], re.I):
            return 'error_page_marker', visible
        return ('visible_text_truncated' if truncated else 'visible_text'), visible
    except (OSError, EOFError, ValueError):
        return 'unreadable', ''


def listing_intervals(path):
    if path is None:
        return {}
    columns, reader = csv_rows(path)
    if not columns['code'] or not (columns['listed'] or columns['delisted']):
        raise ValueError('listing CSV needs code and listed_from and/or delisted_from')
    intervals = {}
    for row in reader:
        code = normalize_code(get(row, columns, 'code'))
        start, end = (get(row, columns, key) for key in ('listed', 'delisted'))
        if not code or code in intervals or not (start or end):
            raise ValueError('invalid or duplicate listing entry on line {}'.format(reader.line_num))
        if any(value and next(dates(value), '') != value for value in (start, end)) or (start and end and start >= end):
            raise ValueError('invalid listing interval on line {}'.format(reader.line_num))
        intervals[code] = (start, end)
    return intervals


def write_csv(path, fields, rows):
    with path.open('x', encoding='utf-8-sig', newline='') as output:
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('/mnt/data/stock'))
    parser.add_argument('--shards', type=Path, help='Existing daily_shards directory')
    parser.add_argument('--raw', type=Path, help='Existing raw HTML tree (defaults to --root)')
    parser.add_argument('--listing-csv', type=Path, help='Authoritative CSV: code, listed_from, delisted_from (first non-listed day)')
    parser.add_argument('--inspect-metrics', action='store_true', help='Write HTML marker counts for each target date')
    parser.add_argument('--window', type=int, default=21, help='Maximum comparison distance in calendar days (default 21)')
    args = parser.parse_args()
    if args.window < 1:
        parser.error('--window must be positive')
    shards_root = args.shards
    if shards_root is None:
        locations = [args.root / 'daily_shards', Path.home() / 'stock_analysis' / 'daily_shards']
        locations.extend(sorted((Path.home() / 'stock_analysis').glob('*/daily_shards')))
        existing = sorted({path.resolve() for path in locations if path.is_dir()})
        if len(existing) > 1:
            parser.error('multiple daily_shards directories; use --shards: {}'.format(existing))
        shards_root = existing[0] if existing else locations[0]
    raw_root = args.raw or args.root
    shard_files, shard_scan_errors = inventory(shards_root)
    if not shard_files:
        print('No dated CSV/TSV shards under {}. Set --shards to the existing directory.'.format(shards_root), file=sys.stderr)
    raw_files, raw_scan_errors = inventory(raw_root, set(TARGETS))
    if not raw_files and not raw_scan_errors:
        raw_scan_errors.append('No dated HTML found for any target under {}'.format(raw_root))
    day_data = {}
    for day, paths in sorted(shard_files.items()):
        if any(abs((date.fromisoformat(day) - date.fromisoformat(target)).days) <= args.window for target in TARGETS):
            day_data[day] = read_day(paths, day)
    valid = {
        day: {code for code, records in rows.items()
              if all(record[0] in ACCEPTED for record in records)}
        for day, (rows, _) in day_data.items()
    }
    intervals = listing_intervals(args.listing_csv)
    summaries, candidates, metrics = [], [], []
    for day in TARGETS:
        current, errors = day_data.get(day, ({}, []))
        nearby = sorted(other for other, codes in valid.items()
                        if codes and other not in STALE and other not in TARGETS
                        and date.fromisoformat(other).weekday() < 5 and not day_data[other][1]
                        and abs((date.fromisoformat(other) - date.fromisoformat(day)).days) <= args.window)
        floor = 0.8 * median([len(valid[other]) for other in nearby]) if nearby else 0
        usable = [other for other in nearby if len(valid[other]) >= floor]
        prev = next((other for other in reversed(usable) if other < day), '')
        following = next((other for other in usable if other > day), '')
        before, after = valid.get(prev, set()), valid.get(following, set())
        indexed = defaultdict(list)
        evidence = {}
        counts = Counter()
        unattributed = 0
        marker_counts = Counter()
        for path in raw_files[day]:
            relative = path.relative_to(raw_root).as_posix()
            codes = set(CODE.findall(DATE.sub(' ', relative).upper()))
            if len(codes) == 1:
                indexed[codes.pop()].append(path)
            else:
                unattributed += 1
            if args.inspect_metrics:
                state, visible = inspect_html(path)
                evidence[path] = state
                marker_counts['readable_visible_files'] += state.startswith('visible_text')
                marker_counts['truncated_files'] += state == 'visible_text_truncated'
                if state.startswith('visible_text'):
                    for key, pattern in MARKERS.items():
                        marker_counts[key] += bool(re.search(pattern, visible, re.I))
        good_codes = valid.get(day, set())
        for code in sorted((before | after | current.keys() | indexed.keys()) - good_codes):
            rows = current.get(code, [])
            paths = indexed.get(code, [])
            start, end = intervals.get(code, ('', ''))
            raw_states = []
            for path in paths:
                if path not in evidence:
                    evidence[path] = inspect_html(path)[0]
                raw_states.append(evidence[path])
            if (start and day < start) or (end and day >= end):
                kind, action = 'confirmed_non_listing', 'exclude_per_listing_csv'
            elif rows:
                kind = next(record[0] for record in rows if record[0] not in ACCEPTED)
                action = 'review_shard_row'
            elif errors or day not in shard_files or shard_scan_errors:
                kind, action = 'shard_unavailable', 'verify_shard'
            elif code not in before or code not in after:
                if paths and code not in before and code not in after:
                    kind, action = 'review_raw_only', 'verify_code_and_shard'
                else:
                    kind, action = 'possible_listing_boundary', 'verify_listing_and_comparison_coverage'
            elif paths and all(state == 'unreadable' for state in raw_states):
                kind, action = 'raw_unreadable', 'verify_file_access'
            elif paths and not any(state.startswith('visible_text') for state in raw_states):
                kind, action = 'raw_parse_or_status_issue', 'review_html'
            elif paths:
                kind, action = 'raw_present_shard_missing', 'verify_trade_date_and_reparse'
            elif raw_scan_errors or unattributed:
                kind, action = 'raw_coverage_uncertain', 'verify_raw_layout_or_access'
            else:
                kind, action = 'missing_raw_file', 'verify_listing_then_consider_recollection'
            counts[kind] += 1
            nearby_rows = day_data.get(prev, ({}, []))[0].get(code, []) + day_data.get(following, ({}, []))[0].get(code, [])
            candidates.append(dict(date=day, code=code, name=next((r[1] for r in rows + nearby_rows if r[1]), ''),
                                   classification=kind, action=action, previous=prev, next=following,
                                   in_previous=int(code in before), in_next=int(code in after),
                                   shard_row_issues=' | '.join(sorted({r[0] for r in rows})),
                                   row_status=' | '.join(sorted({r[2] for r in rows if r[2]})),
                                   trade_date=' | '.join(sorted({r[3] for r in rows if r[3]})),
                                   raw_paths=' | '.join(map(str, paths)), raw_evidence=' | '.join(raw_states),
                                   listed_from=start, delisted_from=end))
        issues = errors + shard_scan_errors
        if day not in shard_files:
            issues = issues + ['no dated supported shard found']
        summaries.append(dict({key: counts[key] for key in SUMMARY[11:-3]},
                              date=day, shard_paths=' | '.join(map(str, shard_files.get(day, []))),
                              shard_issue=' | '.join(issues), previous=prev, next=following,
                              previous_valid=len(before), next_valid=len(after), valid=len(good_codes),
                              unverified_valid=sum(all(r[0] == 'unverified_valid' for r in current[code])
                                                   for code in good_codes),
                              zero_volume_no_trade=sum(any(r[0] == 'zero_volume_no_trade' for r in current[code])
                                                       for code in good_codes),
                              raw_files=len(raw_files[day]),
                              candidate_count=sum(counts.values()),
                              raw_unattributed_files=unattributed,
                              raw_scan_errors=' | '.join(raw_scan_errors)))
        if args.inspect_metrics:
            metrics.append(dict(date=day, raw_files=len(raw_files[day]),
                                **{key: marker_counts[key] for key in ('readable_visible_files', 'truncated_files', *MARKERS)}))
    output_base = (Path.home() / 'stock_analysis').resolve()
    for source in (Path('/mnt/data/stock'), args.root, shards_root, raw_root):
        source = source.resolve()
        if source == output_base or source in output_base.parents:
            parser.error('output would be inside an input tree: {}'.format(source))
    output_base.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix='partial_audit_' + datetime.now().strftime('%Y%m%d_%H%M%S_'),
                                   dir=str(output_base)))
    write_csv(output / 'summary.csv', SUMMARY, summaries)
    write_csv(output / 'missing_candidates.csv', CANDIDATES, candidates)
    if args.inspect_metrics:
        write_csv(output / 'html_metrics.csv', list(metrics[0]), metrics)
    print('Date        Previous     Next         Valid  Candidates  Raw HTML  Notes')
    for row in summaries:
        notes = []
        if row['shard_issue']:
            notes.append('shard issue')
        if not row['previous'] or not row['next']:
            notes.append('comparison gap')
        if row['raw_scan_errors'] or row['raw_unattributed_files']:
            notes.append('raw coverage uncertain')
        print('{date}  {prev:11}  {nxt:11}  {valid:5}  {candidate_count:10}  {raw_files:8}  {notes}'.format(
            prev=row['previous'] or '-', nxt=row['next'] or '-', notes=', '.join(notes), **row))
    print(output)
    return 0 if shard_files and any(row['previous'] and row['next'] for row in summaries) else 2


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, EOFError, ValueError, csv.Error) as error:
        sys.exit('Audit error: {}'.format(error))
