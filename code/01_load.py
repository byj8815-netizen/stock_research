"""Load the submitted processed CSVs into a local cache; no raw files required."""
import csv
import gzip
import os
from pathlib import Path
import argparse
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
OUT = ROOT / "outputs" / "final"


def load():
    # Two rows per stock, one for close and one for volume; dates are columns.
    with gzip.open(DATA / "price_panel.csv.gz", "rt", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        dates = np.array(next(reader)[5:])
        stocks, values = [], []
        for row in reader:
            if row[4] != "close":
                raise ValueError("Expected close row")
            vol = next(reader)
            if row[:4] != vol[:4] or vol[4] != "volume":
                raise ValueError("Unpaired stock")
            stocks.append(row[:4])
            values.append([row[5:], vol[5:]])
    stocks = np.asarray(stocks)
    values = np.asarray(values, dtype=np.float32)
    assert values.shape == (2586, 2, 550)
    assert len(set(stocks[:, 0])) == 2586 and len(set(dates)) == 550
    OUT.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(OUT / "price_panel.npz", dates=dates, stocks=stocks, values=values)
    return dates, stocks, values


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw-root", default=os.environ.get("STOCK_RAW_ROOT"),
                   help="Optional archive location for documentation; no archive is read by this step.")
    args = p.parse_args()
    dates, stocks, values = load()
    print(f"{len(stocks)} stocks, {len(dates)} dates; {dates[0]} to {dates[-1]}")
    if args.raw_root:
        print("Original archive is optional. See docs/run_market_research.md for raw extraction.")
