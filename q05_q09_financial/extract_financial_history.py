#!/usr/bin/env python3
"""Extract date-stamped financial rows from the original stock HTML archive."""

import argparse
import csv
import gzip
import json
from pathlib import Path
import re

import audit_financial_html as audit


BASE = Path.home() / "stock_analysis"
CALENDAR = BASE / "full_volume_research/volume_recovery_analysis_kph9z2kz/krx_volume/collection_quality.csv"
FIELDS = ["snapshot_date", "code", "metric", "scope", "period_end_month",
          "kind", "raw_value", "header", "table", "source"]
METRICS = {
    "eps": "EPS", "bps": "BPS", "dividend_per_share": "주당배당금",
    "dividend_yield": "시가배당률", "net_profit": "당기순이익",
}


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def extract_day(day, codes, output):
    csv_path = output / (day + ".csv.gz")
    stats_path = output / (day + ".json")
    if csv_path.is_file() and stats_path.is_file():
        return json.loads(stats_path.read_text(encoding="utf-8"))
    folder = audit.ROOT / day
    stats = dict(date=day, expected_codes=len(codes), present_files=0, readable_files=0,
                 files_with_values=0, unreadable_files=0, no_values_files=0, rows=0)
    temp = output / (day + ".csv.gz.tmp")
    with gzip.open(temp, "wt", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(FIELDS)
        for path in sorted(folder.glob("*.html")):
            code = path.stem.upper()
            if code not in codes:
                continue
            stats["present_files"] += 1
            try:
                html = audit.read_html(path)
            except (OSError, UnicodeError):
                stats["unreadable_files"] += 1
                continue
            stats["readable_files"] += 1
            found = set()
            for table, _, metric, _, _, values in audit.inspect(html):
                for period, kind, value, header, scope in values:
                    found.add((metric, scope, period, kind, value, header, table))
            stats["files_with_values" if found else "no_values_files"] += 1
            stats["rows"] += len(found)
            for metric, scope, period, kind, value, header, table in sorted(found):
                writer.writerow((day, code, metric, scope, period, kind, value, header, table, path))
    temp.replace(csv_path)
    stats_temp = output / (day + ".json.tmp")
    stats_temp.write_text(json.dumps(stats), encoding="utf-8")
    stats_temp.replace(stats_path)
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calendar", type=Path, default=CALENDAR)
    parser.add_argument("--archive", type=Path, default=audit.ROOT)
    parser.add_argument("--master", type=Path, default=BASE / "step08g_final/step08g4_master_universe.csv")
    parser.add_argument("--output", type=Path, default=BASE)
    parser.add_argument("--run-name", default="financial_history_full_v1")
    parser.add_argument("--start", default=audit.START)
    parser.add_argument("--end", default=audit.END)
    parser.add_argument("--pilot", action="store_true", help="Use the same eight stocks as the initial audit")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.run_name):
        parser.error("Use a simple run name")
    if args.pilot and args.run_name == "financial_history_full_v1":
        args.run_name = "financial_history_pilot_v1"
    audit.ROOT = args.archive
    dates = sorted(r["date"] for r in read_csv(args.calendar)
                   if r["usable"].lower() == "true" and args.start <= r["date"] <= args.end)
    if not dates or len(dates) != len(set(dates)):
        raise ValueError("Empty or duplicated analysis calendar")
    sector_rows = read_csv(Path(__file__).resolve().parents[1] / "preprocessing/sectors/volume_report_sectors.csv")
    codes = set(audit.STOCKS) if args.pilot else {r["code"].strip().upper().zfill(6) for r in sector_rows}
    if not args.pilot:
        codes.update(r["code"].strip().upper().zfill(6) for r in read_csv(args.master) if r["code"].strip())
    audit.METRICS.update(METRICS)
    run = args.output / args.run_name
    daily = run / "daily_financial"
    daily.mkdir(parents=True, exist_ok=True)
    signature = dict(schema=1, dates=dates, codes=sorted(codes), metrics=audit.METRICS)
    settings = run / "settings.json"
    if settings.exists():
        if json.loads(settings.read_text(encoding="utf-8")) != signature:
            raise ValueError("Inputs differ from the saved run; use a distinct --run-name")
    else:
        settings.write_text(json.dumps(signature, ensure_ascii=False), encoding="utf-8")
    print(f"Extracting {len(dates):,} dates for {len(codes):,} stock codes", flush=True)
    summary = []
    for i, day in enumerate(dates, 1):
        summary.append(extract_day(day, codes, daily))
        if i == 1 or i % 10 == 0 or i == len(dates):
            print(f"{i}/{len(dates)} {day} | rows {summary[-1]['rows']:,}", flush=True)
    with (run / "coverage.csv").open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)
    for field in ("present_files", "readable_files", "files_with_values", "unreadable_files", "rows"):
        print(f"{field}: {sum(row[field] for row in summary):,}")
    print(run)


if __name__ == "__main__":
    main()
