#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 8-G: auditable common-stock universe builder.

This script NEVER writes to /mnt/data/stock. Input CSVs are read-only.

Workflow:
  python step08g_build_final_universe.py inspect
  python step08g_build_final_universe.py build --config ~/stock_analysis/step08g_config.json

Inspect creates a CSV inventory and a JSON configuration TEMPLATE in the output folder.
Edit that template to point at the ACTUAL step 8-A..8-F CSV files and columns.
Do not run build until you have checked the mapping and evidence values.

Required master input: a CSV containing ALL observed 4,813 security codes.
Required official input: an 8-C CSV containing official security type evidence.
Other audit inputs optional; they enrich the output but do not silently
upgrade a security's official type.
"""
import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

BASE = Path.home() / 'stock_analysis'
RAW = Path(__import__('os').environ.get('STOCK_RAW_ROOT', '/mnt/data/stock'))
OUT = BASE / 'step08g'
EXPECTED = 4813


def ensure_output(path):
    path = path.resolve()
    if path == RAW or RAW in path.parents:
        raise ValueError('REFUSING TO WRITE INSIDE ORIGINAL STOCK DIRECTORY')
    path.mkdir(parents=True, exist_ok=True)
    return path


def read_csv(path):
    path = Path(path).expanduser().resolve()
    if not path.is_file() or path.suffix.lower() != '.csv':
        raise ValueError(f'CSV not found: {path}')
    for encoding in ('utf-8-sig', 'cp949', 'euc-kr'):
        try:
            with path.open('r', encoding=encoding, newline='') as f:
                reader = csv.DictReader(f)
                if not reader.fieldnames:
                    raise ValueError(f'No CSV header: {path}')
                rows = list(reader)
                return rows, reader.fieldnames
        except UnicodeDecodeError:
            continue
    raise ValueError(f'Cannot decode CSV: {path}')


def write_csv(path, rows, columns):
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)


def norm_code(value):
    s = str(value or '').strip().upper()
    if re.fullmatch(r'\d{1,6}(?:\.0+)?', s):
        s = s.split('.')[0].zfill(6)
    elif re.fullmatch(r'A[0-9A-Z]{6}', s):
        s = s[1:]  # Seven-character vendor prefix, not part of six-character code
    return s


def inspect(args):
    output = ensure_output(Path(args.output))
    root = Path(args.search_root).expanduser().resolve()
    if root == RAW or RAW in root.parents:
        raise ValueError('Inspect the analysis-result folder, not original HTML files')
    records = []
    for path in sorted(root.rglob('*.csv')):
        if output in path.parents:
            continue
        try:
            rows, headers = read_csv(path)
            samples = {h: sorted({str(r.get(h, '')).strip()[:90] for r in rows[:100] if str(r.get(h, '')).strip()})[:8] for h in headers}
            records.append({'path': str(path), 'rows': len(rows), 'columns': ' | '.join(headers), 'sample_values_json': json.dumps(samples, ensure_ascii=False)})
        except Exception as e:
            records.append({'path': str(path), 'rows': '', 'columns': '', 'sample_values_json': f'ERROR: {e}'})
    inventory = output / 'step08g_input_inventory.csv'
    write_csv(inventory, records, ['path', 'rows', 'columns', 'sample_values_json'])
    template = {
        '_instructions': 'REPLACE every path/column with verified values from step08g_input_inventory.csv. Evidence values must be EXACT values found in your source CSV. Never guess.',
        'expected_master_count': EXPECTED,
        'master': {'path': '', 'code_column': '', 'name_column': '', 'market_column': ''},
        'official': {'path': '', 'code_column': '', 'type_column': '', 'name_column': '', 'market_column': '',
                     'confirmed_common_values': [], 'confirmed_noncommon_values': []},
        'audits': [
            {'label': '8D', 'path': '', 'code_column': '', 'columns_to_copy': []},
            {'label': '8E', 'path': '', 'code_column': '', 'columns_to_copy': []},
            {'label': '8F', 'path': '', 'code_column': '', 'columns_to_copy': []}
        ]
    }
    config = output / 'step08g_config_TEMPLATE.json'
    if not config.exists():
        config.write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'CSV files inspected: {len(records)}')
    print(f'Inventory: {inventory}')
    print(f'Config template: {config}')
    print('NEXT: inspect CSV headers and source values; fill config; run build --config ...')


def check_columns(fields, mapping, keys, label):
    for k in keys:
        col = mapping.get(k, '')
        if not col or col not in fields:
            raise ValueError(f'{label}: invalid/missing {k}={col!r}; available={fields}')
    for k in ('name_column', 'market_column'):
        col = mapping.get(k, '')
        if col and col not in fields:
            raise ValueError(f'{label}: unknown {k}={col!r}')


def keyed(rows, code_column, label):
    result = {}
    duplicates = []
    invalid = []
    for r in rows:
        code = norm_code(r.get(code_column))
        if not re.fullmatch(r'[0-9A-Z]{6}', code):
            invalid.append(code)
            continue
        if code in result:
            duplicates.append(code)
        else:
            result[code] = r
    if invalid or duplicates:
        raise ValueError(f'{label}: invalid codes={invalid[:12]}, duplicate codes={duplicates[:12]} (fix source/mapping; no silent deduplication)')
    return result


def build(args):
    output = ensure_output(Path(args.output))
    config = json.loads(Path(args.config).read_text(encoding='utf-8'))
    m, o = config['master'], config['official']
    master_rows, mf = read_csv(m['path'])
    official_rows, of = read_csv(o['path'])
    check_columns(mf, m, ['code_column'], 'master')
    check_columns(of, o, ['code_column', 'type_column'], 'official')
    master = keyed(master_rows, m['code_column'], 'master')
    official = keyed(official_rows, o['code_column'], 'official')
    expected = int(config.get('expected_master_count', EXPECTED))
    if len(master) != expected:
        raise ValueError(f'Master universe contains {len(master)} unique codes, expected {expected}. STOP: verify master input.')
    common = {str(v).strip() for v in o.get('confirmed_common_values', [])}
    noncommon = {str(v).strip() for v in o.get('confirmed_noncommon_values', [])}
    if not common or not noncommon or common & noncommon:
        raise ValueError('Configure distinct nonempty confirmed_common_values and confirmed_noncommon_values from actual official CSV')
    unknown_official = sorted({str(r.get(o['type_column'], '')).strip() for r in official_rows} - common - noncommon)
    if unknown_official:
        print('WARNING: unmapped official type values will be PENDING:', unknown_official)
    audit_maps = []
    for a in config.get('audits', []):
        if not a.get('path'):
            continue
        rows, fields = read_csv(a['path'])
        check_columns(fields, a, ['code_column'], f'audit {a["label"]}')
        for col in a.get('columns_to_copy', []):
            if col not in fields:
                raise ValueError(f'audit {a["label"]}: missing requested column {col}')
        audit_maps.append((a, keyed(rows, a['code_column'], f'audit {a["label"]}')))
    all_rows = []
    conflicts = []
    extra_official = sorted(set(official) - set(master))
    for code, mr in sorted(master.items()):
        orow = official.get(code, {})
        typ = str(orow.get(o['type_column'], '')).strip()
        if typ in common:
            status = 'CONFIRMED_COMMON'
            reason = 'official_security_type_common'
        elif typ in noncommon:
            status = 'EXCLUDED_NONCOMMON'
            reason = 'official_security_type_noncommon'
        else:
            status = 'PENDING_VERIFICATION'
            reason = 'official_type_missing_or_unmapped'
        mn = str(mr.get(m.get('name_column', ''), '')).strip()
        on = str(orow.get(o.get('name_column', ''), '')).strip()
        mm = str(mr.get(m.get('market_column', ''), '')).strip()
        om = str(orow.get(o.get('market_column', ''), '')).strip()
        issues = []
        if mn and on and mn != on:
            issues.append('NAME_MISMATCH_REVIEW')
        if mm and om and mm != om:
            issues.append('MARKET_MISMATCH_REVIEW')
        # Flag, do not automatically discard confirmed common shares on name changes.
        row = {'code': code, 'master_name': mn, 'official_name': on, 'master_market': mm,
               'official_market': om, 'official_type': typ, 'classification': status,
               'classification_reason': reason, 'review_flags': ';'.join(issues),
               'official_record_present': '1' if orow else '0'}
        for a, amap in audit_maps:
            ar = amap.get(code, {})
            prefix = re.sub(r'[^A-Za-z0-9_]', '_', a['label'])
            row[f'{prefix}_record_present'] = '1' if ar else '0'
            for col in a.get('columns_to_copy', []):
                row[f'{prefix}_{col}'] = ar.get(col, '')
        all_rows.append(row)
        if issues:
            conflicts.append(row)
    columns = list(all_rows[0])
    files = {
        'step08g_master_universe.csv': all_rows,
        'step08g_confirmed_common.csv': [r for r in all_rows if r['classification'] == 'CONFIRMED_COMMON'],
        'step08g_pending_verification.csv': [r for r in all_rows if r['classification'] == 'PENDING_VERIFICATION'],
        'step08g_excluded.csv': [r for r in all_rows if r['classification'] == 'EXCLUDED_NONCOMMON'],
        'step08g_conflicts.csv': conflicts,
    }
    for filename, rows in files.items():
        write_csv(output / filename, rows, columns)
    counts = Counter(r['classification'] for r in all_rows)
    summary = [{'metric': k, 'value': v} for k, v in [
        ('total_master', len(all_rows)),
        ('confirmed_common', counts['CONFIRMED_COMMON']),
        ('pending_verification', counts['PENDING_VERIFICATION']),
        ('excluded_noncommon', counts['EXCLUDED_NONCOMMON']),
        ('review_flags', len(conflicts)),
        ('official_codes_not_in_master', len(extra_official)),
        ('classified_total', sum(counts.values()))]]
    write_csv(output / 'step08g_summary.csv', summary, ['metric', 'value'])
    (output / 'step08g_official_codes_not_in_master.txt').write_text('\n'.join(extra_official), encoding='utf-8')
    (output / 'step08g_run_config_snapshot.json').write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding='utf-8')
    assert sum(counts.values()) == expected
    print('\n8-G COMPLETED — classification based on mapped OFFICIAL security types only')
    for x in summary:
        print(f'  {x["metric"]}: {x["value"]}')
    print('Output:', output)
    print('IMPORTANT: pending verification is NOT included in confirmed common stocks.')
    print('IMPORTANT: delisting evidence is audit context, NOT proof of common-stock type.')
    print('IMPORTANT: verify historical type changes, date coverage, and review flags before Step 9.')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('command', choices=['inspect', 'build'])
    p.add_argument('--search-root', default=str(BASE))
    p.add_argument('--output', default=str(OUT))
    p.add_argument('--config', help='Verified JSON configuration file, required for build')
    args = p.parse_args()
    if args.command == 'inspect':
        inspect(args)
    else:
        if not args.config:
            p.error('build requires --config (filled and checked JSON file)')
        build(args)

if __name__ == '__main__':
    main()
