#!/usr/bin/env python3
"""Build a separate, verified 2024-11-22 recovery CSV on the stock server."""

from argparse import ArgumentParser
import csv
from datetime import datetime
from io import StringIO
from pathlib import Path
import re
from tempfile import mkdtemp


DAY = "2024-11-22"
BASE = Path.home() / "stock_analysis"
FOLDER = BASE / "recovery_20241122_20261123_142106_xw7ks9fe"
SHARD = BASE / "full_volume_research/full_baseline_20261115/daily_shards" / (DAY + ".csv")


def code(value):
    value = value.strip().upper().zfill(6)
    if not re.fullmatch(r"[0-9][0-9A-Z]{5}", value):
        raise ValueError("Invalid stock code: " + value)
    return value


def read_index(path, key, required):
    data = path.read_bytes()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp949")
    reader = csv.DictReader(StringIO(text))
    missing = set(required) - set(reader.fieldnames or [])
    if missing:
        raise ValueError("{}: missing columns {}".format(path.name, sorted(missing)))
    rows = {}
    for row in reader:
        ticker = code(row[key])
        if ticker in rows:
            raise ValueError("{}: duplicate code {}".format(path.name, ticker))
        rows[ticker] = row
    return rows


def integer(value):
    value = value.strip().replace(",", "")
    return int(value) if value.isdecimal() else None


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--shard", type=Path, default=SHARD)
    parser.add_argument("--audit", type=Path, help="missing_candidates.csv from the partial-date audit")
    parser.add_argument("--krx", type=Path, default=FOLDER / "krx_20241122.csv")
    parser.add_argument("--output", type=Path, default=FOLDER)
    args = parser.parse_args()
    existing = read_index(args.shard, "code", ["code", "trading_date", "status", "close", "volume"])
    if args.audit:
        candidates = {}
        with args.audit.open(encoding="utf-8-sig", newline="") as file:
            for row in csv.DictReader(file):
                if row["date"] == DAY and row["classification"] == "missing_raw_file":
                    ticker = code(row["code"])
                    if ticker in candidates:
                        raise ValueError("Duplicate audit candidate: " + ticker)
                    candidates[ticker] = row
    else:
        candidates = read_index(FOLDER / "lookup_candidates.csv", "code", ["code", "date"])
    krx_path = args.krx
    krx = read_index(krx_path, "종목코드", ["종목코드", "종목명", "시장구분", "시가", "종가", "거래량"])
    if len(existing) != 706 or len(candidates) != 1705 or existing.keys() & candidates.keys():
        raise ValueError("Expected 706 existing and 1,705 distinct candidate codes")
    if any(row["date"] != DAY for row in candidates.values()):
        raise ValueError("Unexpected candidate date")
    rows = []
    traded = volume_equal = 0
    for ticker in sorted(existing.keys() | candidates.keys()):
        if ticker not in krx:
            raise ValueError("Code absent from KRX: " + ticker)
        official = krx[ticker]
        original = existing.get(ticker, {})
        source_date = original.get("trading_date", DAY)
        status = original.get("status", "").strip()
        if source_date.strip() != DAY or (original and status not in {"TRADED_VALID", "ZERO_VOLUME_NO_TRADE"}):
            raise ValueError("Unexpected existing date or status: " + ticker)
        opening, close, volume = (integer(official[key]) for key in ("시가", "종가", "거래량"))
        if close is None or close <= 0 or volume is None or (volume and not opening):
            raise ValueError("Invalid KRX prices or volume: " + ticker)
        if status == "TRADED_VALID":
            if integer(original["close"]) != close:
                raise ValueError("Existing valid close differs from KRX: " + ticker)
            traded += 1
            volume_equal += integer(original["volume"]) == volume
        rows.append({
            "date": DAY, "code": ticker, "name": official["종목명"], "market": official["시장구분"],
            "open": opening or "", "close": close, "volume": volume,
            "krx_open_reported": official["시가"],
            "origin": "existing" if original else "missing_raw_file",
            "original_status": status, "original_close": original.get("close", ""),
            "original_volume": original.get("volume", ""),
            "original_no_trade_krx_positive_volume": int(status == "ZERO_VOLUME_NO_TRADE" and volume > 0),
            "source_file": str(krx_path),
        })
    if (traded, volume_equal) != (700, 114):
        raise ValueError("KRX cross-check differs from previous result: {} traded, {} volume matches".format(
            traded, volume_equal))
    args.output.mkdir(parents=True, exist_ok=True)
    output = Path(mkdtemp(prefix="verified_" + datetime.now().strftime("%Y%m%d_%H%M%S_"),
                          dir=str(args.output))) / "recovered_20241122.csv"
    with output.open("x", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print("Rows: {} (existing {}, recovered {})".format(len(rows), len(existing), len(candidates)))
    print("Existing traded rows: {} close matches, {} volume matches".format(traded, volume_equal))
    print("Blank open: {}".format(sum(row["open"] == "" for row in rows)))
    print("Original no-trade / positive KRX volume: {}".format(sum(
        row["original_no_trade_krx_positive_volume"] for row in rows)))
    print(output)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, csv.Error) as error:
        raise SystemExit("Recovery stopped: " + str(error))
