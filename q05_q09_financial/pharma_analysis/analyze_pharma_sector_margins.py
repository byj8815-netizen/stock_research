"""Compare margin levels and quarterly margin changes across the saved pharmaceutical sector."""

import argparse
from collections import Counter, defaultdict
from datetime import date, timedelta
from math import prod
from pathlib import Path
from statistics import mean, median
from tempfile import mkdtemp

from analyze_pharma20_official_events import BASE, BENCHMARK, FINANCIAL, PRICE, number, read, write
from prepare_pharma_sector_calendar import END_DAY, PERIODS


def first_margins(dates, root, names):
    observed = {}
    for i, day in enumerate(dates):
        path = root / (day + ".csv.gz")
        if not path.is_file():
            raise SystemExit(f"Financial snapshot missing: {path}")
        pairs = defaultdict(set)
        for row in read(path):
            if row["scope"] != "quarterly" or row["metric"] != "operating_margin" or row["kind"] != "unmarked":
                continue
            key = row["code"].strip().upper().zfill(6), row["period_end_month"]
            if key[0] not in names or key[1] not in (*PERIODS, "2023-12") or key in observed:
                continue
            value = number(row["raw_value"].rstrip("%"))
            if value is not None:
                pairs[key].add(value)
        observed.update({key:(i, values) for key, values in pairs.items()})
        if (i + 1) % 100 == 0:
            print(f"Margin snapshots: {i + 1}/{len(dates)}", flush=True)
    return observed


def quote_windows(dates, price, requests):
    quotes = {}
    for i, codes in sorted(requests.items()):
        prices = defaultdict(set)
        day = dates[i]
        for row in read(price / "daily_shards" / (day + ".csv")):
            code = row["code"].strip().upper().zfill(6)
            if code not in codes or row["trading_date"] != day or row["status"] not in {
                    "TRADED_VALID", "ZERO_VOLUME_NO_TRADE"}:
                continue
            close = number(row["close"])
            if close is not None and close > 0:
                prices[code].add(close)
        quotes.update({(code, i):next(iter(values)) for code, values in prices.items() if len(values) == 1})
    return quotes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calendar", type=Path, required=True)
    parser.add_argument("--snapshots", type=Path, default=FINANCIAL)
    parser.add_argument("--price", type=Path, default=PRICE)
    parser.add_argument("--benchmark", type=Path, default=BENCHMARK)
    args = parser.parse_args()
    source = list(read(args.calendar))
    names = {r["code"]:r["name"] for r in source}
    pre_formation = {(r["code"],r["period"]) for r in source if r["evidence_type"] == "설립 전"}
    dates = sorted(r["date"] for r in read(args.price / "collection_quality.csv") if r["usable"].strip().lower() == "true")
    if len(dates) != 550 or len(set(dates)) != 550 or not names:
        raise SystemExit("The 550-session price calendar and nonempty stock list are required.")
    market = {}
    for r in read(args.benchmark):
        day = r.pop("date")
        values = [number(v) for v in r.values()]
        if len(values) == 41 and all(v is not None and v > -1 for v in values):
            market[day] = mean(values)
    observed = first_margins(dates, args.snapshots, names)
    audit, requests = [], defaultdict(set)
    for code, name in names.items():
        for pidx, period in enumerate(PERIODS):
            key = code, period
            i, margins = observed.get(key, (None, set()))
            prior_i, prior_values = observed.get((code, PERIODS[pidx - 1] if pidx else "2023-12"), (None, set()))
            margin = next(iter(margins)) if len(margins) == 1 else None
            prior = (next(iter(prior_values)) if len(prior_values) == 1 and i is not None
                     and prior_i <= i else None)
            start = i + 1 if i is not None else None
            close = date.fromisoformat(f"{period}-{END_DAY[period[-2:]]}")
            status = ("before_formation" if key in pre_formation else "missing_margin" if not margins else
                      "conflicting_margin" if margin is None else
                      "invalid_observation_date" if not close < date.fromisoformat(dates[i]) <= close + timedelta(days=120) else
                      "incomplete_price_window" if start + 20 >= len(dates) else "candidate")
            row = dict(code=code, name=name, period=period, snapshot=dates[i] if i is not None else "",
                       margin_pct=margin, prior_margin_pct=prior,
                       margin_change_pp=round(margin - prior, 6) if margin is not None and prior is not None else None,
                       return_start="", return_end="", raw_return_pct=None, benchmark_return_pct=None,
                       market_difference_pp=None, status=status)
            audit.append((row, start))
            if status == "candidate":
                for j in range(start, start + 21):
                    requests[j].add(code)
    prices = quote_windows(dates, args.price, requests)
    grouped = defaultdict(list)
    periods = defaultdict(list)
    for row, start in audit:
        if row["status"] != "candidate":
            continue
        row.update(return_start=dates[start], return_end=dates[start + 20])
        values = [prices.get((row["code"], i)) for i in range(start, start + 21)]
        window = dates[start + 1:start + 21]
        if any(v is None for v in values) or any(day not in market for day in window):
            row["status"] = "missing_price_or_benchmark"
        elif any(abs(b / a - 1) > .5 for a, b in zip(values, values[1:])):
            row["status"] = "price_discontinuity"
        else:
            raw = 100 * (values[-1] / values[0] - 1)
            benchmark = 100 * (prod(1 + market[d] for d in window) - 1)
            row.update(status="included", raw_return_pct=raw, benchmark_return_pct=benchmark,
                       market_difference_pp=raw - benchmark)
            periods[row["period"]].append(row)
    for period, rows in periods.items():
        midpoint = median(r["margin_pct"] for r in rows)
        for row in rows:
            value, delta = row["margin_pct"], row["margin_change_pp"]
            level = "높음" if value > midpoint else "낮음" if value < midpoint else "중앙값과 같음"
            direction = "미확인" if delta is None else "상승" if delta > 0 else "하락" if delta < 0 else "동일"
            for stage in (period, "전체"):
                grouped[stage, "이익률 수준", level].append(row)
                grouped[stage, "직전 분기 대비", direction].append(row)
    summaries = []
    for (period, dimension, group), rows in sorted(grouped.items()):
        summaries.append(dict(period=period, dimension=dimension, group=group, n=len(rows),
                              median_return_pct=median(r["raw_return_pct"] for r in rows),
                              median_market_difference_pp=median(r["market_difference_pp"] for r in rows),
                              above_market=sum(r["market_difference_pp"] > 0 for r in rows)))
    out = Path(mkdtemp(prefix="pharma_sector_q1_margins_", dir=BASE))
    details = [row for row, _ in audit]
    write(out / "margin_events.csv", list(details[0]), details)
    fields = "period dimension group n median_return_pct median_market_difference_pp above_market".split()
    write(out / "margin_summary.csv", fields, summaries)
    print("Audit:", dict(Counter(r["status"] for r in details)))
    for row in summaries:
        if row["period"] == "전체":
            print(*(row[field] for field in fields[1:]), sep=" | ")
    print(out)


if __name__ == "__main__":
    main()
