"""Reproduce the endpoint sector-share, log-rank and top-N comparisons."""

from argparse import ArgumentParser
from collections import defaultdict
from math import log2
from pathlib import Path
from statistics import median
from tempfile import mkdtemp

import analyze_market_cap_ranks as rank


def market_shares(stocks, sectors):
    totals = defaultdict(int)
    total = sum(stock["cap"] for stock in stocks.values())
    for code, stock in stocks.items():
        totals[sectors.get(code, "미분류")] += stock["cap"]
    return {sector: cap / total * 100 for sector, cap in totals.items()}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rank.BASE = args.input
    before, after = rank.snapshot(rank.START), rank.snapshot(rank.END)
    mapping = Path(__file__).resolve().parents[1] / "preprocessing/sectors/volume_report_sectors.csv"
    sectors = {rank.code(r["code"]): r["sector"] for r in rank.read(mapping, ["code", "sector"])}
    first, last = market_shares(before, sectors), market_shares(after, sectors)
    shares = []
    for sector in sorted(first.keys() | last.keys()):
        start, end = first.get(sector, 0), last.get(sector, 0)
        shares.append(dict(sector=sector, start_percent=start, end_percent=end, change_pp=end-start))
    shares.sort(key=lambda row: abs(row["change_pp"]), reverse=True)
    moves = defaultdict(list)
    common = before.keys() & after.keys()
    for code in common:
        sector = sectors.get(code)
        r0, r1 = before[code]["rank"], after[code]["rank"]
        if sector and sector != "미분류" and min(r0, r1) <= 300:
            moves[sector].append((r0-r1, log2(r0/r1)))
    movement = [
        dict(sector=sector, n=len(values), median_rank_gain=median(r for r, _ in values),
             median_log2_rank_gain=median(log for _, log in values),
             fraction_up=sum(r > 0 for r, _ in values)/len(values))
        for sector, values in sorted(moves.items()) if len(values) >= 5
    ]
    sensitivity = [
        dict(window_days=1, top_n=n,
             stayed=sum(before[c]["rank"] <= n and after[c]["rank"] <= n for c in common))
        for n in (10, 30, 50)
    ]
    args.output.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix="endpoint_comparisons_", dir=str(args.output)))
    rank.save(folder / "sector_market_cap_share.csv", list(shares[0]), shares)
    rank.save(folder / "sector_rank_sensitivity.csv",
              ["sector", "n", "median_rank_gain", "median_log2_rank_gain", "fraction_up"], movement)
    rank.save(folder / "top_n_retention.csv", list(sensitivity[0]), sensitivity)
    print(folder)


if __name__ == "__main__":
    main()
