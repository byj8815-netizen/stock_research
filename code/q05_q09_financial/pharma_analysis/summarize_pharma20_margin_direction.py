"""Group observed quarter-on-quarter margin changes by subsequent return direction."""
import csv
from collections import defaultdict
from pathlib import Path
from statistics import median

base = Path.home() / "stock_analysis"
files = list(base.glob("pharma20_q1_quarterly_*/quarterly_stocks.csv"))
if not files:
    raise SystemExit("quarterly_stocks.csv not found")
source = max(files, key=lambda path: path.stat().st_mtime)
with source.open(encoding="utf-8-sig", newline="") as stream:
    rows = list(csv.DictReader(stream))
lookup = {(row["code"], row["period"]): row for row in rows}
if len(lookup) != len(rows):
    raise ValueError("Duplicate stock-quarter")
groups = defaultdict(list)
details = []
for row in rows:
    year, month = map(int, row["period"].split("-"))
    previous = f"{year - 1}-12" if month == 3 else f"{year}-{month - 3:02d}"
    prior = lookup.get((row["code"], previous))
    outcome = row["return_20_pct"]
    if (not prior or not prior["margin_pct"] or not row["margin_pct"]
        or not prior["first_observed"] < row["first_observed"]
        or prior["review"] in {"first_observation_unusable", "conflicting_margin"}
        or not outcome or row["review"]):
        continue
    before, after, ret = map(float, (prior["margin_pct"], row["margin_pct"], outcome))
    delta = round(after - before, 6)
    direction = "상승" if delta > 0 else "하락" if delta < 0 else "동일"
    groups[row["period"], direction].append(ret)
    details.append([row["period"], row["code"], row["name"], previous, before, after,
                    delta, ret, direction, "플러스" if ret > 0 else "마이너스" if ret < 0 else "0"])

def save(name, header, data):
    target = source.parent / name
    with target.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(data)

summary = []
for (period, direction), values in sorted(groups.items()):
    positive = sum(x > 0 for x in values)
    negative = sum(x < 0 for x in values)
    summary.append([period, direction, len(values), positive, negative,
                    len(values) - positive - negative, round(100*positive/len(values), 2),
                    round(median(values), 2)])
save("margin_direction_stocks.csv",
     ["분기","종목코드","종목명","직전분기","직전이익률(%)","이번이익률(%)",
      "이익률변화(%p)","이후20거래일수익률(%)","이익률방향","수익률부호"], details)
header = ["분기","이익률방향","종목수","수익률플러스","수익률마이너스","수익률0",
          "플러스비율(%)","수익률중앙값(%)"]
save("margin_direction_summary.csv", header, summary)
print(*header, sep=" | ")
for row in summary:
    print(*row, sep=" | ")
print(source.parent)