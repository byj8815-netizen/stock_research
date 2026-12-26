#!/usr/bin/env python3
"""Validate and export six independent KRX recovery files."""

from argparse import ArgumentParser
import csv
from collections import Counter
from datetime import datetime
from pathlib import Path
from tempfile import mkdtemp

from build_krx_recovery import code, integer, read_index


BASE = Path.home() / "stock_analysis"
SHARDS = BASE / "full_volume_research/full_baseline_20261115/daily_shards"
AUDIT = BASE / "partial_audit_20261123_141727_a_1m4h9a/missing_candidates.csv"
EXPECTED = {
    "2024-09-04": 721, "2024-09-11": 1411, "2024-10-15": 1595,
    "2024-10-18": 903, "2024-11-21": 1623, "2025-08-08": 1335,
}
FIELDS = [
    "date", "code", "name", "market", "open", "close", "volume", "krx_open_reported",
    "origin", "original_status", "original_close", "original_volume",
    "original_no_trade_krx_positive_volume", "source_file",
]
COUNTS = [
    "existing", "candidates", "traded_compared", "close_matches", "volume_matches",
    "candidate_rows_saved", "rows_saved", "unresolved", "blank_open",
    "no_trade_krx_positive_volume",
]


def save(path, fields, rows):
    with path.open("x", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def build(day, candidates, shard_path, krx_path):
    existing = read_index(shard_path, "code", ["code", "trading_date", "status", "close", "volume"])
    krx = read_index(krx_path, "종목코드", ["종목코드", "종목명", "시장구분", "시가", "종가", "거래량"])
    markets = {row["시장구분"].strip().upper() for row in krx.values()}
    if not {"KOSPI", "KOSDAQ"} <= markets:
        raise ValueError("KRX file must include KOSPI and KOSDAQ")
    if existing.keys() & candidates:
        raise ValueError("Candidate codes overlap with existing rows")
    totals = Counter(existing=len(existing), candidates=len(candidates))
    rows, review = [], []
    for ticker in sorted(existing.keys() | candidates):
        original = existing.get(ticker, {})
        official = krx.get(ticker, {})
        origin = "existing" if original else "missing_raw_file"
        status = original.get("status", "").strip()
        opening, close, volume = (integer(official.get(key, "")) for key in ("시가", "종가", "거래량"))
        before_close = integer(original.get("close", ""))
        before_volume = integer(original.get("volume", ""))
        reason = ""
        if not official:
            reason = "absent_from_krx"
        elif close is None or close <= 0 or volume is None or (volume and not opening):
            reason = "invalid_krx_values"
        elif original and (original["trading_date"].strip() != day
                           or status not in {"TRADED_VALID", "ZERO_VOLUME_NO_TRADE"}):
            reason = "unexpected_original_status_or_date"
        elif status == "TRADED_VALID":
            totals["traded_compared"] += 1
            totals["close_matches"] += before_close == close
            totals["volume_matches"] += before_volume == volume
            if before_close != close:
                reason = "existing_close_mismatch"
        if reason:
            review.append(dict(date=day, code=ticker, origin=origin, reason=reason,
                               original_close=original.get("close", ""), krx_close=close))
            continue
        no_trade_diff = status == "ZERO_VOLUME_NO_TRADE" and volume > 0
        totals["candidate_rows_saved"] += not original
        totals["blank_open"] += not opening
        totals["no_trade_krx_positive_volume"] += no_trade_diff
        rows.append(dict(
            date=day, code=ticker, name=official["종목명"], market=official["시장구분"],
            open=opening or "", close=close, volume=volume, krx_open_reported=official["시가"],
            origin=origin, original_status=status, original_close=original.get("close", ""),
            original_volume=original.get("volume", ""),
            original_no_trade_krx_positive_volume=int(no_trade_diff), source_file=str(krx_path),
        ))
    if not totals["close_matches"]:
        raise ValueError("No same-date existing close matched KRX; verify the CSV's selected date")
    totals.update(rows_saved=len(rows), unresolved=len(review))
    if len(rows) + len(review) != len(existing) + len(candidates):
        raise ValueError("Output row counts do not reconcile")
    return rows, review, dict(date=day, note="", **{key: totals[key] for key in COUNTS})


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=BASE)
    parser.add_argument("--shards", type=Path, default=SHARDS)
    parser.add_argument("--audit", type=Path, default=AUDIT)
    parser.add_argument("--output", type=Path, default=BASE)
    args = parser.parse_args()
    candidates = {day: set() for day in EXPECTED}
    with args.audit.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            day = row["date"]
            if day in candidates and row["classification"] == "missing_raw_file":
                ticker = code(row["code"])
                if ticker in candidates[day]:
                    raise ValueError("Duplicate audit candidate: {} {}".format(day, ticker))
                candidates[day].add(ticker)
    if any(len(candidates[day]) != count for day, count in EXPECTED.items()):
        raise ValueError("Candidate counts differ from the verified audit")
    args.output.mkdir(parents=True, exist_ok=True)
    output = Path(mkdtemp(prefix="recovery_batch_" + datetime.now().strftime("%Y%m%d_%H%M%S_"),
                          dir=str(args.output)))
    reports, unresolved = [], []
    print("Date        Close matched  Volume matched  Recovered  Review")
    for day in EXPECTED:
        compact = day.replace("-", "")
        path = args.input / ("krx_" + compact + ".csv")
        try:
            rows, review, report = build(day, candidates[day], args.shards / (day + ".csv"), path)
        except (OSError, ValueError, csv.Error) as error:
            reports.append(dict(date=day, candidates=EXPECTED[day], note=str(error)))
            print("{}  ERROR: {}".format(day, error))
            continue
        save(output / ("recovered_" + compact + ".csv"), FIELDS, rows)
        unresolved.extend(review)
        reports.append(report)
        print("{}  {:>13}  {:>14}  {:>9}  {:>6}".format(
            day, "{}/{}".format(report["close_matches"], report["traded_compared"]),
            "{}/{}".format(report["volume_matches"], report["traded_compared"]),
            report["candidate_rows_saved"], report["unresolved"]))
    save(output / "summary.csv", ["date", *COUNTS, "note"], reports)
    save(output / "needs_review.csv", ["date", "code", "origin", "reason", "original_close", "krx_close"], unresolved)
    print(output)
    return 2 if any(report["note"] or report.get("unresolved") for report in reports) else 0


if __name__ == "__main__":
    raise SystemExit(main())
