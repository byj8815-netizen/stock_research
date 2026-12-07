"""Build a preliminary earnings event table from targeted archived snapshots."""
import csv
import gzip
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

base = Path.home() / "stock_analysis"
folder = base / "pharma20_q1_quarterly_uhd5haf2"
fin = base / "financial_history_full_v1"
price = base / "full_volume_research/volume_recovery_analysis_kph9z2kz/krx_volume"
sector_file = base / "sector_dispersion_20261123_153822_j5dajmli/sector_daily_returns_fixed.csv"

def read(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as file:
        yield from csv.DictReader(file)

def save(name, fields, items):
    with (folder / name).open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(fields)
        writer.writerows(items)

def number(value):
    try:
        x = float(value.replace(",", "").strip())
        return x if math.isfinite(x) else None
    except ValueError:
        return None

dates = sorted(row["date"] for row in read(price / "collection_quality.csv")
               if row["usable"].strip().lower() == "true")
if len(dates) != 550 or len(set(dates)) != 550:
    raise SystemExit("Expected the saved 550-session calendar.")
index = {day:i for i,day in enumerate(dates)}
market = {}
for row in read(sector_file):
    day = row.pop("date")
    valid = [v for x in row.values() if (v := number(x)) is not None]
    if len(row) == len(valid) == 41:
        market[index[day]] = mean(valid)

requests = defaultdict(set)
events = {}
for row in read(folder / "quarterly_stocks.csv"):
    if not row["first_observed"] or not row["margin_pct"] or row["review"] in {
        "first_observation_unusable", "conflicting_margin"
    }:
        continue
    key = row["code"], row["period"]
    i = index[row["first_observed"]]
    events[key] = (row["name"], i)
    for j in range(max(0, i-20), min(len(dates), i+3)):
        requests[j].add(key)
observations = defaultdict(lambda: defaultdict(set))
for j, keys in sorted(requests.items()):
    for row in read(fin / "daily_financial" / (dates[j] + ".csv.gz")):
        key = row["code"].strip().upper().zfill(6), row["period_end_month"]
        if key not in keys or row["scope"] != "quarterly" or row["metric"] != "operating_profit":
            continue
        value = number(row["raw_value"])
        if value is not None:
            observations[key][j,row["kind"]].add(value)

quote_requests = defaultdict(set)
verified = []
audit = []
for key, (name, anchor) in events.items():
    series = observations[key]
    actual_days = sorted(j for j,kind in series if kind == "unmarked")
    if not actual_days:
        audit.append([*key,name,dates[anchor],"","","","","no_actual_in_window"])
        continue
    i = actual_days[0]
    actuals = series[i,"unmarked"]
    earlier = sorted(j for j,kind in series if kind == "estimate" and j < i)
    if len(actuals) != 1 or i == max(0,anchor-20) or not earlier:
        reason = ("actual_conflict" if len(actuals) != 1 else
                  "already_actual_at_window_start" if i == max(0,anchor-20) else "no_prior_estimate")
        audit.append([*key,name,dates[anchor],dates[i],"","","",reason])
        continue
    e = earlier[-1]
    estimates = series[e,"estimate"]
    actual = next(iter(actuals))
    if len(estimates) != 1:
        audit.append([*key,name,dates[anchor],dates[i],dates[e],actual,"","estimate_conflict"])
        continue
    estimate = next(iter(estimates))
    if i < 10 or i+10 >= len(dates):
        audit.append([*key,name,dates[anchor],dates[i],dates[e],actual,estimate,"incomplete_calendar_window"])
        continue
    verified.append((key,name,anchor,i,e,actual,estimate))
    for j in range(i-10,i+11):
        quote_requests[j].add(key[0])

quotes = {}
for j,codes in sorted(quote_requests.items()):
    for row in read(price / "daily_shards" / (dates[j] + ".csv")):
        code = row["code"].strip().upper().zfill(6)
        if code in codes and row["trading_date"] == dates[j] and row["status"] in {
            "TRADED_VALID", "ZERO_VOLUME_NO_TRADE"
        }:
            value = number(row["close"])
            if value is not None and value > 0:
                if (code,j) in quotes and quotes[code,j] != value:
                    raise ValueError(f"Conflicting quote: {code} {dates[j]}")
                quotes[code,j] = value

daily = []
groups = defaultdict(list)
for key,name,anchor,i,e,actual,estimate in verified:
    prices = [quotes.get((key[0],j)) for j in range(i-10,i+11)]
    reason = ""
    if any(x is None for x in prices) or any(j not in market for j in range(i-9,i+11)):
        reason = "missing_quote_or_market"
    elif any(abs(b/a-1) > .5 for a,b in zip(prices,prices[1:])):
        reason = "price_discontinuity_review"
    audit.append([*key,name,dates[anchor],dates[i],dates[e],actual,estimate,reason or "included"])
    if reason:
        continue
    direction = "상회" if actual > estimate else "하회" if actual < estimate else "일치"
    factors = [1.0]
    for j in range(i-9,i+11):
        factors.append(factors[-1]*(1+market[j]))
    for k,(close,factor) in enumerate(zip(prices,factors)):
        offset = k-10
        raw = (close/prices[9]-1)*100
        benchmark = (factor/factors[9]-1)*100
        excess = raw-benchmark
        daily.append([*key,name,dates[i],dates[e],offset,direction,raw,benchmark,excess])
        groups[direction,offset].append((raw,excess))
save("q2_event_audit.csv",["code","period","name","margin_first_observed","profit_first_observed",
     "estimate_snapshot","actual_raw","estimate_raw","status"],audit)
save("q2_event_daily.csv",["code","period","name","profit_first_observed","estimate_snapshot",
     "offset","group","return_pct","market_pct","market_difference_pp"],daily)
results = [[group,offset,len(values),round(median(r for r,_ in values),2),
            round(median(e for _,e in values),2)] for (group,offset),values in sorted(groups.items())]
save("q2_event_summary.csv",["group","offset","events","median_return_pct","median_market_difference_pp"],results)
from collections import Counter
print("Audit:", dict(Counter(row[-1] for row in audit)))
print("Group | Offset | Events | Median return (%) | Median market difference (pp)")
for row in results:
    if row[1] in (-10,-1,0,1,3,5,10):
        print(*row,sep=" | ")
print(folder)