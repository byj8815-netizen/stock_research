"""Measure stock returns around documented pharma earnings releases."""

import argparse
import csv
import gzip
import math
import tempfile
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from statistics import mean, median


BASE = Path.home() / "stock_analysis"
PRICE = BASE / "full_volume_research/volume_recovery_analysis_kph9z2kz/krx_volume"
FINANCIAL = BASE / "financial_history_full_v1/daily_financial"
BENCHMARK = BASE / "sector_dispersion_20261123_153822_j5dajmli/sector_daily_returns_fixed.csv"
OFFSETS = (-10, -5, -1, 0, 1, 3, 5, 10)


def read(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as file:
        yield from csv.DictReader(file)


def write(path, fields, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def number(value):
    try:
        numeric = float(value.replace(",", "").strip())
        return numeric if math.isfinite(numeric) else None
    except (AttributeError, ValueError):
        return None


def session_index(dates, day, clock, shift_unknown=False):
    after_close = clock >= "15:30" if clock else shift_unknown
    return (bisect_right if after_close else bisect_left)(dates, day)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calendar", type=Path, required=True)
    parser.add_argument("--price", type=Path, default=PRICE)
    parser.add_argument("--financial", type=Path, default=FINANCIAL)
    parser.add_argument("--benchmark", type=Path, default=BENCHMARK)
    parser.add_argument("--expected-stocks", type=int, default=20)
    args = parser.parse_args()
    if not args.financial.is_dir():
        raise SystemExit(f"Financial snapshot directory not found: {args.financial}")
    source = list(read(args.calendar))
    keys = {(r["code"], r["period"]) for r in source}
    if (len(source) != len(keys) or len({r["code"] for r in source}) != args.expected_stocks
            or len(source) != args.expected_stocks * 10):
        raise SystemExit("Expected ten distinct quarter rows per requested stock.")
    dates = sorted(r["date"] for r in read(args.price / "collection_quality.csv")
                   if r["usable"].strip().lower() == "true")
    if len(dates) != 550 or len(set(dates)) != 550:
        raise SystemExit("Expected the existing 550-session price dataset.")
    date_index = {day: i for i, day in enumerate(dates)}
    market = {}
    for row in read(args.benchmark):
        day = row.pop("date")
        daily = [number(value) for value in row.values()]
        if day in date_index and len(daily) == 41 and all(v is not None for v in daily):
            market[date_index[day]] = mean(daily)
    if not market:
        raise SystemExit("No complete observations in the 41-sector benchmark.")

    events = {}
    anchors = {}
    quote_requests = defaultdict(set)
    for row in source:
        key = row["code"], row["period"]
        direct = row["earliest_documented_quarter_release_date"]
        day = direct or row["annual_profit_public_date"]
        basis = ("periodic" if row["evidence_type"] == "정기보고서" else "direct" if direct else
                 "annual_inferred" if day else "pre_formation" if row["evidence_type"] == "설립 전"
                 else "missing_release_date")
        clock = row["matched_exchange_filing_time_kst"] if direct else ""
        events[key] = dict(code=key[0], period=key[1], name=row["name"], basis=basis,
                           release_date=day, exchange_time_kst=clock)
        if not day:
            continue
        primary = session_index(dates, day, clock)
        late = session_index(dates, day, clock, shift_unknown=True)
        anchors[key] = {"recorded_time": primary, "unknown_after_close": late}
        for anchor in {primary, late}:
            if anchor >= 10 and anchor + 10 < len(dates):
                for i in range(anchor - 10, anchor + 11):
                    quote_requests[i].add(key[0])

    quotes = defaultdict(set)
    for i, codes in sorted(quote_requests.items()):
        for row in read(args.price / "daily_shards" / (dates[i] + ".csv")):
            code = row["code"].strip().upper().zfill(6)
            if (code in codes and row["trading_date"] == dates[i]
                    and row["status"] in {"TRADED_VALID", "ZERO_VOLUME_NO_TRADE"}):
                close = number(row["close"])
                if close is not None and close > 0:
                    quotes[code, i].add(close)

    daily = []
    audit = []
    price_eligible = set()
    for key, event in events.items():
        if key not in anchors:
            audit.append({**event, "timing": "", "reaction_day": "", "status": event["basis"]})
            continue
        for timing, anchor in anchors[key].items():
            result = {**event, "timing": timing,
                      "reaction_day": dates[anchor] if anchor < len(dates) else "",
                      "status": "included"}
            audit.append(result)
            if anchor < 10 or anchor + 10 >= len(dates):
                result["status"] = "incomplete_price_window"
                continue
            window = range(anchor - 10, anchor + 11)
            closes = [quotes.get((key[0], i), set()) for i in window]
            if any(len(values) != 1 for values in closes):
                result["status"] = "missing_or_conflicting_quote"
                continue
            prices = [next(iter(values)) for values in closes]
            if any(i not in market or market[i] <= -1 for i in range(anchor - 9, anchor + 11)):
                result["status"] = "missing_or_invalid_benchmark"
                continue
            if any(abs(b / a - 1) > .5 for a, b in zip(prices, prices[1:])):
                result["status"] = "price_discontinuity"
                continue
            price_eligible.add(key)
            factors = [1.0]
            for i in range(anchor - 9, anchor + 11):
                factors.append(factors[-1] * (1 + market[i]))
            for offset, (close, factor) in enumerate(zip(prices, factors), start=-10):
                raw = (close / prices[9] - 1) * 100
                benchmark = (factor / factors[9] - 1) * 100
                daily.append({**event, "timing": timing, "reaction_day": dates[anchor],
                              "offset": offset, "return_pct": raw, "benchmark_pct": benchmark,
                              "market_difference_pp": raw - benchmark})

    # Only inspect sessions needed for eligible direct or periodic events.
    # Estimates must be strictly before the release date even for after-close filings.
    requests = defaultdict(set)
    for key in sorted(price_eligible):
        event = events[key]
        if event["basis"] == "annual_inferred":
            continue
        day = event["release_date"]
        start = (date.fromisoformat(day) - timedelta(days=90)).isoformat()
        end = (date.fromisoformat(day) + timedelta(days=60)).isoformat()
        for i in range(bisect_left(dates, start), bisect_right(dates, end)):
            requests[i].add(key)
    observations = defaultdict(lambda: defaultdict(set))
    missing_snapshots = set()
    for i, requested in sorted(requests.items()):
        path = args.financial / (dates[i] + ".csv.gz")
        if not path.is_file():
            missing_snapshots.update(requested)
            continue
        for row in read(path):
            key = row["code"].strip().upper().zfill(6), row["period_end_month"]
            if (key not in requested or row["scope"] != "quarterly"
                    or row["metric"] != "operating_profit"):
                continue
            kind = row["kind"]
            before_release = dates[i] < events[key]["release_date"]
            if (kind, before_release) not in {("estimate", True), ("unmarked", False)}:
                continue
            value = number(row["raw_value"])
            if value is not None:
                observations[key][dates[i], kind].add(value)

    surprise = {}
    for key, event in events.items():
        series = observations[key]
        estimates = sorted(day for day, kind in series if kind == "estimate")
        actuals = sorted(day for day, kind in series if kind == "unmarked")
        estimated_day = estimates[-1] if estimates else ""
        actual_day = actuals[0] if actuals else ""
        estimate = series.get((estimated_day, "estimate"), set())
        actual = series.get((actual_day, "unmarked"), set())
        a = next(iter(actual)) if len(actual) == 1 else None
        e = next(iter(estimate)) if len(estimate) == 1 else None
        status = ("price_excluded" if key not in price_eligible else
                  "annual_inferred" if event["basis"] == "annual_inferred" else
                  "missing_archive_days" if key in missing_snapshots else
                  "no_prior_estimate" if not estimate else
                  "no_archived_actual" if not actual else
                  "conflicting_values" if a is None or e is None else "included")
        group = ""
        if status == "included":
            group = "상회" if a > e else "하회" if a < e else "일치"
        surprise[key] = dict(estimate_snapshot=estimated_day, actual_snapshot=actual_day,
                             estimate_raw=e, actual_raw=a, surprise=group, surprise_status=status)

    groups = defaultdict(list)
    for row in daily:
        row.update(surprise[row["code"], row["period"]])
        group = row["surprise"]
        cohorts = [row["basis"]]
        if row["basis"] in {"direct", "periodic"}:
            cohorts.append("direct_plus_periodic")
        cohorts.append("all_available")
        for cohort in cohorts:
            groups[cohort, row["timing"], "전체", row["offset"]].append(row)
            if group:
                groups[cohort, row["timing"], group, row["offset"]].append(row)
    summary = []
    for (cohort, timing, group, offset), members in sorted(groups.items()):
        summary.append(dict(cohort=cohort, timing=timing, group=group, offset=offset,
                            events=len(members), stocks=len({r["code"] for r in members}),
                            median_return_pct=round(median(r["return_pct"] for r in members), 4),
                            median_market_difference_pp=round(
                                median(r["market_difference_pp"] for r in members), 4)))
    for row in audit:
        row.update(surprise[row["code"], row["period"]])

    BASE.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix="pharma20_q2_official_", dir=BASE))
    write(out / "event_audit.csv", list(audit[0]), audit)
    day_fields = list(next(iter(events.values()))) + [
        "timing", "reaction_day", "offset", "return_pct", "benchmark_pct", "market_difference_pp",
        *next(iter(surprise.values())).keys()]
    write(out / "event_daily.csv", day_fields, daily)
    fields = "cohort timing group offset events stocks median_return_pct median_market_difference_pp"
    write(out / "event_summary.csv", fields.split(), summary)
    print("Price audit:", dict(Counter((r["basis"], r["status"]) for r in audit
                                      if r["timing"] != "unknown_after_close")))
    print("Surprise audit:", dict(Counter(r["surprise_status"] for r in surprise.values())))
    print("Cohort | Timing | Group | Day | Events | Median raw % | Median vs benchmark pp")
    for row in summary:
        primary = row["cohort"] == "direct" and row["timing"] == "recorded_time"
        sensitivity = (row["cohort"] in {"direct", "direct_plus_periodic", "all_available"}
                       and row["group"] == "전체" and row["offset"] in {0, 5, 10})
        if (primary and row["offset"] in OFFSETS) or sensitivity:
            print(*(row[field] for field in fields.split() if field != "stocks"), sep=" | ")
    print(out)


if __name__ == "__main__":
    main()
