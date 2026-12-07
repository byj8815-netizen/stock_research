"""Recover older archived estimate observations for Q2's missing cases."""
import csv
import gzip
import math
from collections import Counter, defaultdict
from pathlib import Path

base = Path.home() / "stock_analysis"
folder = base / "pharma20_q1_quarterly_uhd5haf2"
history = base / "financial_history_full_v1"

def read(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)

dates = sorted(row["date"] for row in read(history / "coverage.csv"))
if len(dates) != 550 or len(set(dates)) != 550:
    raise SystemExit("Expected 550 distinct saved snapshot dates.")
positions = {day: pos for pos,day in enumerate(dates)}
cases = {}
wanted = defaultdict(set)
for row in read(folder / "q2_event_audit.csv"):
    if row["status"] != "no_prior_estimate":
        continue
    key = row["code"], row["period"]
    if key in cases:
        raise ValueError(f"Duplicate case: {key}")
    idx = positions[row["profit_first_observed"]]
    cases[key] = (row["name"],idx)
    for pos in range(max(0,idx-60),idx):
        wanted[pos].add(key)
if not cases:
    raise SystemExit("No no_prior_estimate cases in q2_event_audit.csv.")
estimates = defaultdict(lambda: defaultdict(set))
earlier_actuals = {}
for pos, keys in sorted(wanted.items()):
    source = history / "daily_financial" / (dates[pos] + ".csv.gz")
    for row in read(source):
        if row["metric"] != "operating_profit" or row["scope"] != "quarterly":
            continue
        key = row["code"].strip().upper().zfill(6),row["period_end_month"]
        if key not in keys:
            continue
        try:
            value = float(row["raw_value"].replace(",", "").strip())
        except ValueError:
            continue
        if not math.isfinite(value):
            continue
        if row["kind"] == "estimate":
            estimates[key][pos].add(value)
        elif row["kind"] == "unmarked":
            earlier_actuals.setdefault(key,pos)

counts = Counter()
target = folder / "q2_missing_estimate_review.csv"
with target.open("w", encoding="utf-8-sig", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(["code","period","name","previous_actual_observation","earlier_actual_observation",
                     "estimate_snapshot","estimate_raw","sessions_before_actual","lookback_sessions","status"])
    for key,(name,idx) in sorted(cases.items()):
        actual = earlier_actuals.get(key,idx)
        candidates = {pos: values for pos,values in estimates[key].items() if pos < actual}
        pos = max(candidates,default=None)
        values = candidates[pos] if pos is not None else set()
        estimate = next(iter(values)) if len(values) == 1 else ""
        if actual < idx:
            status = "earlier_actual_review"
        elif len(values) == 1:
            status = "estimate_found"
        elif values:
            status = "estimate_conflict"
        else:
            status = "no_estimate_found"
        counts[status] += 1
        writer.writerow([*key,name,dates[idx],dates[actual] if actual < idx else "",
                         dates[pos] if pos is not None else "",estimate,
                         actual-pos if pos is not None else "",min(60,idx),status])
print(f"{len(cases)} cases | {len(wanted)} relevant snapshot dates")
for status,count in sorted(counts.items()):
    print(status,count)
print(target)