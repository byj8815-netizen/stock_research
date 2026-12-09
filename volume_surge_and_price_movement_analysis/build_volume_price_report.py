#!/usr/bin/env python3
"""Package the verified server panel into a standalone interactive HTML."""

from argparse import ArgumentParser
import base64
import csv
import gzip
import json
from pathlib import Path
from tempfile import mkdtemp

import numpy as np


BASE = Path.home() / "stock_analysis/full_volume_research/volume_recovery_analysis_kph9z2kz/krx_volume"
HERE = Path(__file__).resolve().parent
RECOVERED = set("2024-09-04 2024-09-11 2024-10-15 2024-10-18 2024-11-21 2024-11-22 2025-08-08".split())
MARKETS = {"KOSPI": "코스피", "KOSDAQ": "코스닥", "KOSDAQ GLOBAL": "코스닥", "KONEX": "코넥스"}


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        yield from csv.DictReader(source)


def ticker(value):
    return value.strip().upper().zfill(6)


def main():
    global BASE
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=BASE)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    BASE = args.input
    out_dir = args.output or BASE.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    calendar = [r["date"] for r in rows(BASE / "collection_quality.csv") if r["usable"].lower() == "true"]
    if len(calendar) != 550 or sorted(set(calendar)) != calendar or not RECOVERED <= set(calendar):
        raise ValueError("Expected the verified 550-day calendar, including all seven restored dates")
    sectors = {ticker(r["code"]): r["sector"] for r in rows(Path(__file__).resolve().parents[1] / "preprocessing/sectors/volume_report_sectors.csv")}
    panel = {}
    stocks = {}
    for index, date in enumerate(calendar):
        seen = set()
        for r in rows(BASE / "daily_shards" / (date + ".csv")):
            if r["trading_date"] != date or r["status"] not in {"TRADED_VALID", "ZERO_VOLUME_NO_TRADE"}:
                continue
            code = ticker(r["code"])
            if code in seen:
                raise ValueError("Duplicate quote: {} {}".format(date, code))
            seen.add(code)
            if code not in panel:
                panel[code] = np.full((2, len(calendar)), np.nan, dtype="<f4")
            market = r["market"].strip()
            stocks[code] = [code, r["name"], MARKETS.get(market.upper(), market), sectors.get(code) or "미분류"]
            try:
                close, volume = float(r["close"]), float(r["volume"])
            except ValueError:
                continue
            if np.isfinite(close) and np.isfinite(volume) and close > 0 and volume >= 0:
                panel[code][:, index] = close, volume if r["status"] == "TRADED_VALID" else 0
    codes = sorted(panel)
    payload = base64.b64encode(gzip.compress(np.stack([panel[c] for c in codes]).tobytes())).decode()
    meta = json.dumps({"dates": calendar, "stocks": [stocks[c] for c in codes],
                       "recovered": sorted(RECOVERED)}, ensure_ascii=False).replace("<", "\\u003c")
    template = (HERE / "volume_price_report_template.html").read_text(encoding="utf-8")
    output = Path(mkdtemp(prefix="volume_price_report_", dir=str(out_dir))) / "volume_price_lead_lag.html"
    output.write_text(template.replace("__META__", meta).replace("__PAYLOAD__", payload), encoding="utf-8")
    print("Sessions: {} | stocks: {} | stocks with a sector: {}".format(
        len(calendar), len(codes), sum(stocks[c][3] != "미분류" for c in codes)))
    print(output)


if __name__ == "__main__":
    main()
