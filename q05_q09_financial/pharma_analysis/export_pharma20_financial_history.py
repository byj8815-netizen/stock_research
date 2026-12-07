import csv
import gzip
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from tempfile import mkdtemp

MAPPING = """207940,제약
068270,제약
0126Z0,제약
326030,제약
128940,제약
000100,제약
000250,제약
008930,제약
009420,제약
302440,제약
310210,제약
141080,제약
068760,제약
237690,제약
006280,제약
086450,제약
039200,제약
195940,제약
069620,제약
003090,제약"""
sectors = dict(row.split(",", 1) for row in MAPPING.splitlines())
base = Path.home() / "stock_analysis"
run = base / "financial_history_full_v1"
with (run / "coverage.csv").open(encoding="utf-8-sig", newline="") as file:
    dates = sorted(row["date"] for row in csv.DictReader(file))
if len(dates) != 550 or len(set(dates)) != 550 or any(
    not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) for day in dates
):
    raise SystemExit("Expected 550 distinct dates in coverage.csv.")
files = [run / "daily_financial" / (day + ".csv.gz") for day in dates]
if not all(path.is_file() for path in files):
    raise SystemExit("One or more files listed in coverage.csv are missing.")
folder = Path(mkdtemp(prefix=datetime.now().strftime("pharma20_export_%Y%m%d_%H%M%S_"), dir=base))
target = folder / "pharma20_financial_history.csv.gz"
temporary = target.with_suffix(".tmp")
fields = ["snapshot_date", "code", "metric", "scope", "period_end_month",
          "kind", "raw_value", "header", "table", "source"]
totals = Counter()
seen = set()
with gzip.open(temporary, "wt", encoding="utf-8", newline="") as output:
    writer = csv.DictWriter(output, fieldnames=fields + ["saved_sector"])
    writer.writeheader()
    for i, (day, path) in enumerate(zip(dates, files), 1):
        with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            if reader.fieldnames != fields:
                raise ValueError(f"{path.name}: unexpected CSV columns")
            for row in reader:
                code = row["code"].strip().upper().zfill(6)
                if code in sectors:
                    if row["snapshot_date"] != day:
                        raise ValueError(f"{path.name}: mismatched snapshot date")
                    row.update(code=code, saved_sector=sectors[code])
                    writer.writerow(row)
                    totals[sectors[code]] += 1
                    seen.add(code)
        if i % 50 == 0:
            print(f"{i}/{len(files)} dates", flush=True)
if not seen:
    raise SystemExit("No matching rows.")
temporary.rename(target)
print(f"{len(files)} dates | {len(seen)} stocks | {sum(totals.values()):,} rows")
for label, count in totals.items():
    print(f"{label}: {count:,}")
print("Codes with no rows:", ", ".join(sorted(sectors.keys() - seen)) or "none")
print(target)