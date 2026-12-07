"""Compare existing 20-session pharma returns with matched market returns."""
import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

base = Path.home() / "stock_analysis"
parser = argparse.ArgumentParser()
parser.add_argument("--folder", type=Path, default=base / "pharma20_q1_quarterly_uhd5haf2")
args = parser.parse_args()

def read(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))

def write(name, header, data):
    with (args.folder / name).open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(header)
        writer.writerows(data)

quality = base / "full_volume_research/volume_recovery_analysis_kph9z2kz/krx_volume/collection_quality.csv"
calendar = sorted(r["date"] for r in read(quality) if r["usable"].strip().lower() == "true")
if len(calendar) != 550 or len(set(calendar)) != 550:
    raise SystemExit("Expected the original 550-session calendar.")
index = {day: i for i, day in enumerate(calendar)}
sector_file = base / "sector_dispersion_20261123_153822_j5dajmli/sector_daily_returns_fixed.csv"
market = {}
for row in read(sector_file):
    day = row.pop("date")
    if len(row) != 41 or day in market:
        raise ValueError("Unexpected fixed-sector return file.")
    values = [float(x) for x in row.values() if x and math.isfinite(float(x))]
    if values:
        market[day] = mean(values)

stocks = {(r["period"], r["code"]): r for r in read(args.folder / "quarterly_stocks.csv")}
details = read(args.folder / "margin_direction_stocks.csv")
if not details:
    raise SystemExit("No stock-quarter observations to compare.")
detail_rows = []
groups = defaultdict(list)
for row in details:
    period, code = row["분기"], row["종목코드"]
    direction = row["이익률방향"]
    stock = stocks[period, code]
    start = stock["return_start"]
    i = index[start]
    window = calendar[i+1:i+21]
    if len(window) != 20:
        raise ValueError(f"Invalid stock-return window: {period}, {code}")
    ret = float(row["이후20거래일수익률(%)"])
    if not math.isclose(ret, float(stock["return_20_pct"]), abs_tol=1e-9):
        raise ValueError(f"Mismatched saved return: {period}, {code}")
    market_ret = (math.prod(1 + market[day] for day in window) - 1) * 100 if all(
        day in market for day in window) else None
    excess = ret - market_ret if market_ret is not None else None
    detail_rows.append([period, code, row["종목명"], direction, start, window[-1], ret, market_ret, excess])
    for group_period in (period, "전체"):
        groups[group_period, direction].append((ret, excess))

summary = []
for (period, direction), values in sorted(groups.items()):
    paired = [(ret, ex) for ret, ex in values if ex is not None]
    excess = [ex for _, ex in paired]
    above = sum(ex > 1e-9 for ex in excess)
    summary.append([period, direction, len(values), len(paired), above,
                    round(100*above/len(paired), 2) if paired else None,
                    round(median(ret for ret, _ in paired), 2) if paired else None,
                    round(median(excess), 2) if paired else None])
write("market_adjusted_stocks.csv",
      ["분기","종목코드","종목명","이익률방향","시작종가일","종료종가일",
       "종목수익률(%)","시장수익률(%)","시장대비차이(%p)"], detail_rows)
header = ["분기","이익률방향","기존건수","시장대조건수","시장초과건수","시장초과비율(%)",
          "종목수익률중앙값(%)","시장대비차이중앙값(%p)"]
write("market_adjusted_summary.csv", header, summary)
print(*header, sep=" | ")
for row in summary:
    print(*row, sep=" | ")
print(args.folder)