"""Q1: archived pharmaceutical margins and subsequent stock returns."""
import csv
import gzip
from pathlib import Path
from tempfile import mkdtemp
from statistics import correlation
import math

UNIVERSE = """207940,삼성바이오로직스
068270,셀트리온
0126Z0,삼성에피스홀딩스
326030,SK바이오팜
128940,한미약품
000100,유한양행
000250,삼천당제약
008930,한미사이언스
009420,한올바이오파마
302440,SK바이오사이언스
310210,보로노이
141080,리가켐바이오
068760,셀트리온제약
237690,에스티팜
006280,녹십자
086450,동국제약
039200,오스코텍
195940,HK이노엔
069620,대웅제약
003090,대웅"""
companies = dict(line.split(",", 1) for line in UNIVERSE.splitlines())
root = Path.home() / "stock_analysis"
fin = root / "financial_history_full_v1"
prices = root / "full_volume_research/volume_recovery_analysis_kph9z2kz/krx_volume"
def rows(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)

def number(value):
    try:
        x = float(value.strip().replace(",", "").rstrip("%"))
        return x if math.isfinite(x) else None
    except (ValueError, AttributeError):
        return None

from datetime import date, timedelta

dates = sorted(r["date"] for r in rows(fin / "coverage.csv"))
calendar = sorted(r["date"] for r in rows(prices / "collection_quality.csv")
                  if r["usable"].strip().lower() == "true")
if len(dates) != 550 or dates != calendar or len(set(dates)) != 550:
    raise SystemExit("Expected the same 550 stock and financial snapshot dates.")

end_months = {"03": 31, "06": 30, "09": 30, "12": 31}
first = {}
preexisting = set()
quotes = {}
for i, day in enumerate(dates):
    daily_values = {}
    for r in rows(fin / "daily_financial" / (day + ".csv.gz")):
        if r["scope"] != "quarterly" or r["metric"] != "operating_margin" or r["kind"] != "unmarked":
            continue
        code = r["code"].strip().upper().zfill(6)
        if code not in companies:
            continue
        period = r["period_end_month"]
        if len(period) != 7 or period[:4] not in {"2024", "2025", "2026"} or period[-2:] not in end_months:
            continue
        value = number(r["raw_value"])
        if value is not None:
            daily_values.setdefault((code, period), set()).add(value)
    for key, values in daily_values.items():
        if key not in first:
            first[key] = (i, values)
            cutoff = date.fromisoformat(f"{key[1]}-{end_months[key[1][-2:]]}")
            observed = date.fromisoformat(day)
            if i == 0 or not cutoff < observed <= cutoff + timedelta(days=120):
                preexisting.add(key)
    for r in rows(prices / "daily_shards" / (day + ".csv")):
        code = r["code"].strip().upper().zfill(6)
        if code not in companies or r["trading_date"] != day or r["status"] not in {
            "TRADED_VALID", "ZERO_VOLUME_NO_TRADE"
        }:
            continue
        price = number(r["close"])
        if price is not None and price > 0:
            if (i, code) in quotes and quotes[i, code] != price:
                raise ValueError(f"Conflicting close: {day}, {code}")
            quotes[i, code] = price
    if (i + 1) % 50 == 0:
        print(f"{i+1}/{len(dates)} dates", flush=True)

out = Path(mkdtemp(prefix="pharma20_q1_quarterly_", dir=root))
periods = sorted({p for _, p in first if "2024-03" <= p <= "2026-06"})
records = []
for code, name in companies.items():
    for period in periods:
        key = (code, period)
        year = int(period[:4]) - 1
        previous = first.get((code, f"{year}{period[4:]}"))
        observation = first.get(key)
        if observation is None:
            records.append([code, name, period, "", "", None, None, None, None, None, "missing_margin"])
            continue
        i, values = observation
        margin = next(iter(values)) if len(values) == 1 else None
        prior = next(iter(previous[1])) if previous and previous[0] < i and len(previous[1]) == 1 else None
        delta = margin - prior if margin is not None and prior is not None else None
        start = i + 1
        reason = "first_observation_unusable" if key in preexisting else "conflicting_margin" if margin is None else ""
        returns = []
        for h in (5, 10, 20):
            end_index = start + h
            path = [quotes.get((j, code)) for j in range(start, end_index + 1)]
            valid = not reason and end_index < len(dates) and all(p is not None for p in path)
            returns.append((path[-1] / path[0] - 1) * 100 if valid
                           and not any(abs(b/a-1) > .5 for a,b in zip(path,path[1:])) else None)
        records.append([code,name,period,dates[i],dates[start] if start < len(dates) else "",
                        margin,delta,*returns,reason or ("no_valid_return_window" if all(r is None for r in returns) else "")])

def ranks(values):
    positions = {}
    for i, x in enumerate(sorted(values), 1):
        positions.setdefault(x, []).append(i)
    return [sum(positions[x])/len(positions[x]) for x in values]

def rho(records, x, y):
    a, b = [r[x] for r in records], [r[y] for r in records]
    return correlation(ranks(a), ranks(b)) if len(records) >= 3 and len(set(a)) > 1 and len(set(b)) > 1 else None

def save(name, header, data):
    with (out / name).open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(data)

save("quarterly_stocks.csv",
     ["code","name","period","first_observed","return_start","margin_pct","yoy_margin_pp",
      "return_5_pct","return_10_pct","return_20_pct","review"], records)
summary = []
for period in periods:
    for i,h in enumerate((5,10,20),7):
        sample = [r for r in records if r[2] == period and r[5] is not None and r[i] is not None]
        comparable = [r for r in sample if r[6] is not None]
        summary.append([period,h,len(sample),rho(sample,5,i),len(comparable),
                        rho(comparable,5,i),rho(comparable,6,i)])
save("quarterly_summary.csv", ["period","horizon","level_n","level_rho","paired_n",
                              "paired_level_rho","paired_change_rho"], summary)
for p,h,n,r,paired,level,change in summary:
    if h == 20:
        print(p, "20-session sample:", n, "paired:", paired, "level:", level, "change:", change)
print(out)