#!/usr/bin/env python3
"""Step 9-A-6: revalidate pilot with filename suffix normalization; isolate date/OHLC issues.
Read-only inputs; writes only to a fresh timestamped output directory.
"""
import argparse
import csv
import importlib.util
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from bs4 import BeautifulSoup

DEFAULT_CSV = Path.home() / 'stock_analysis/step09a/multidate_20261114_221447_180359/step09a4_samples.csv'
DEFAULT_PARSER = Path.home() / 'step09a3_validate_html_extraction.py'
PAT = re.compile(r'[0-9A-Z]{6}')

def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

def embedded_date(path):
    soup = BeautifulSoup(path.read_bytes(), 'html.parser')
    for dt in soup.find_all('dt'):
        if dt.get_text(' ', strip=True) != '종목 시세 정보':
            continue
        dl = dt.find_parent('dl')
        if dl is None: continue
        for dd in dl.find_all('dd'):
            text = dd.get_text(' ', strip=True)
            m = re.search(r'(20\d{2})년\s*(\d{1,2})월\s*(\d{1,2})일', text)
            if m:
                y, mo, d = map(int, m.groups())
                return f'{y:04d}-{mo:02d}-{d:02d}'
    return ''

def save_csv(path, rows, cols):
    with path.open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore')
        w.writeheader(); w.writerows(rows)

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--samples', type=Path, default=DEFAULT_CSV)
    p.add_argument('--parser', type=Path, default=DEFAULT_PARSER)
    p.add_argument('--out-root', type=Path, default=Path.home()/'stock_analysis/step09a')
    args = p.parse_args()
    if not args.samples.is_file(): p.error(f'Samples missing: {args.samples}')
    if not args.parser.is_file(): p.error(f'Parser missing: {args.parser}')
    spec = importlib.util.spec_from_file_location('step09a3_original', args.parser)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    prior = read_csv(args.samples)
    if not prior: p.error('Empty input CSV')
    output = []
    for old in prior:
        path = Path(old['file'])
        if not path.is_file():
            new = dict(old)
            new['quality_status'] = 'REVIEW'
            new['quality_flags'] = (old.get('quality_flags','')+';SOURCE_FILE_MISSING').strip(';')
            new['filename_code'] = ''
            new['html_quote_date'] = ''
            new['old_quality_flags'] = old.get('quality_flags','')
            new['filename_pattern'] = 'MISSING_FILE'
            output.append(new)
            continue
        new = mod.parse_file(path)
        stem = path.stem.upper()
        if PAT.fullmatch(stem):
            code, filename_pattern = stem, 'CODE_ONLY'
        else:
            suffix = stem.rsplit('_', 1)[-1]
            if PAT.fullmatch(suffix) and stem.endswith('_'+suffix):
                code, filename_pattern = suffix, 'NAME_UNDERSCORE_CODE'
            else:
                code, filename_pattern = '', 'UNRECOGNIZED'
        flags = set(filter(None, new.get('quality_flags','').split(';')))
        if filename_pattern == 'NAME_UNDERSCORE_CODE':
            flags.discard('INVALID_FILENAME_CODE')
            # Old parser compares embedded HTML code against the entire stem.
            # Re-check embedded code from the stock-specific accessibility quote.
            soup = BeautifulSoup(path.read_bytes(), 'html.parser')
            embedded = ''
            for dt in soup.find_all('dt'):
                if dt.get_text(' ', strip=True) != '종목 시세 정보': continue
                dl = dt.find_parent('dl')
                if dl is None: continue
                joined = ' '.join(dd.get_text(' ', strip=True) for dd in dl.find_all('dd'))
                m = re.search(r'종목코드\s+([0-9A-Z]{6})', joined)
                if m: embedded = m.group(1); break
            if embedded == code:
                flags.discard('CODE_MISMATCH')
            else:
                flags.add('CODE_MISMATCH')
        if not code: flags.add('UNRECOGNIZED_FILENAME_CODE')
        new['code'] = code if code else stem
        new['filename_code'] = code
        new['filename_pattern'] = filename_pattern
        new['html_quote_date'] = embedded_date(path)
        new['old_quality_flags'] = old.get('quality_flags','')
        new['quality_flags'] = ';'.join(sorted(flags))
        new['quality_status'] = 'PASS' if not flags else 'REVIEW'
        output.append(new)
    out = args.out_root / ('revalidation_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    out.mkdir(parents=True, exist_ok=False)
    cols = list(dict.fromkeys(list(mod.FIELDS)+['filename_code','filename_pattern','html_quote_date','old_quality_flags']))
    save_csv(out/'step09a6_revalidated_samples.csv', output, cols)
    review = [r for r in output if r['quality_status']!='PASS']
    save_csv(out/'step09a6_remaining_review.csv', review, cols)
    bydate = defaultdict(lambda: Counter())
    byflag = Counter()
    for r in output:
        bydate[r['date']][r['quality_status']]+=1
        for flag in filter(None,r['quality_flags'].split(';')): byflag[flag]+=1
    summary = [{'date':d,'files':sum(c.values()),'PASS':c['PASS'],'REVIEW':c['REVIEW'], 'pass_rate_pct':round(100*c['PASS']/sum(c.values()),2)} for d,c in sorted(bydate.items())]
    save_csv(out/'step09a6_by_date.csv',summary,['date','files','PASS','REVIEW','pass_rate_pct'])
    save_csv(out/'step09a6_flags.csv',[{'flag':k,'count':v} for k,v in sorted(byflag.items())],['flag','count'])
    print('=== STEP 9-A-6 REVALIDATION ===')
    print('Total:',len(output),'PASS:',len(output)-len(review),'REVIEW:',len(review))
    for r in summary: print(r)
    print('Remaining flags:',dict(byflag))
    for r in review[:30]:
        print('REVIEW',r['date'],r['code'],'quote_date=',r['html_quote_date'], 'OHLC=',tuple(r.get(k) for k in ('open','high','low','close')),'flags=',r['quality_flags'],'file=',r['file'])
    print('Output:',out)
    print('READ ONLY: original HTML and previous analysis outputs unchanged.')
    print('CAUTION: date mismatches and OHLC anomalies are NOT auto-corrected or accepted.')

if __name__=='__main__': main()
