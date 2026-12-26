import csv
import gzip
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from tempfile import mkdtemp

MAPPING = """000020,제약
000100,제약
000220,제약
000230,제약
000250,제약
000520,제약
000640,제약
0007J0,제약
0009K0,생물공학
001060,제약
001360,제약
001540,제약
001630,제약
002210,제약
002390,제약
002620,제약
002630,생물공학
002720,제약
002800,제약
003000,제약
003060,제약
003090,제약
003120,제약
003220,제약
003520,제약
003850,제약
004310,제약
004720,제약
005250,제약
005500,제약
006280,제약
006620,제약
007370,제약
007390,생물공학
007460,제약
007570,제약
0082N0,제약
008490,제약
008930,제약
009290,제약
009300,제약
009420,제약
011000,생물공학
011040,제약
0126Z0,제약
012790,제약
014570,제약
014950,제약
0156T0,제약
016580,제약
017180,제약
018620,제약
018680,제약
019170,제약
023910,제약
028300,건강관리장비와용품
032300,제약
033270,제약
034940,제약
036480,제약
038070,생물공학
039200,제약
041910,제약
041960,제약
044960,제약
047920,제약
049960,생물공학
053030,제약
053950,제약
054050,생물공학
054670,제약
058820,제약
060590,제약
061250,제약
063160,제약
064550,생물공학
065660,제약
066700,제약
067080,제약
067290,제약
067370,생물공학
068270,제약
068760,제약
069620,제약
072020,제약
074430,제약
078140,제약
078160,생물공학
080720,제약
082800,제약
084110,제약
084990,생물공학
086060,제약
086450,제약
086820,생물공학
086890,제약
086900,생물공학
087010,생물공학
092040,생물공학
095700,생물공학
096760,제약
102460,제약
102940,제약
106190,제약
109820,생물공학
109960,제약
114450,제약
115180,제약
115450,제약
118000,제약
128940,제약
131030,제약
141080,제약
142760,제약
145020,생물공학
153710,제약
154030,생물공학
166480,생물공학
170900,제약
174900,생물공학
176750,제약
179530,제약
183490,제약
185490,생물공학
185750,제약
187420,생물공학
187660,제약
191420,생물공학
195940,제약
196170,생물공학
196300,생물공학
199800,생물공학
200230,제약
200670,제약
200780,제약
203400,제약
204840,제약
206650,생물공학
207940,제약
214390,제약
215600,제약
217730,생물공학
220100,제약
222110,생물공학
223250,제약
234080,제약
234690,제약
235980,제약
237690,제약
243070,제약
244460,제약
246250,제약
246710,생물공학
249420,제약
251120,생물공학
260660,제약
261780,제약
263050,생물공학
271980,제약
284620,제약
287840,제약
288330,제약
293480,제약
298060,생물공학
298380,생물공학
299170,제약
299660,생물공학
302440,제약
304360,생물공학
307750,제약
308080,제약
308430,제약
309710,제약
310210,제약
314130,제약
314140,제약
317450,제약
321550,제약
323990,제약
326030,제약
330350,제약
331920,생물공학
334970,제약
338840,생물공학
347850,생물공학
348080,생물공학
352770,생물공학
358570,생물공학
359090,제약
365270,제약
372320,생물공학
373110,생물공학
378800,제약
388610,생물공학
388870,생물공학
389030,생물공학
389470,제약
397030,제약
424870,제약
432980,제약
456070,제약
456160,제약
464280,제약
464490,생물공학
468530,생물공학
471820,제약
475830,제약
476040,생물공학
476060,제약
476830,생물공학
493280,제약"""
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
folder = Path(mkdtemp(prefix=datetime.now().strftime("pharma_export_%Y%m%d_%H%M%S_"), dir=base))
target = folder / "pharma_financial_history.csv.gz"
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
print(target)