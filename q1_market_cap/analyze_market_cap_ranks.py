#!/usr/bin/env python3
"""Compare KOSPI and KOSDAQ market-cap ranks at two study endpoints."""

from argparse import ArgumentParser
import csv
from collections import Counter, defaultdict
from datetime import datetime
from io import StringIO
from pathlib import Path
from statistics import median
from tempfile import mkdtemp


BASE = Path.home() / "stock_analysis"
START = "2024-03-27"
END = "2026-09-02"
MARKETS = {
    "KOSPI": "KOSPI", "코스피": "KOSPI",
    "KOSDAQ": "KOSDAQ", "코스닥": "KOSDAQ", "KOSDAQ GLOBAL": "KOSDAQ",
}
FIELDS = [
    "code", "name_start", "name_end", "sector", "market_start", "market_end",
    "rank_start", "rank_end", "rank_gain", "absolute_rank_move",
    "market_cap_start", "market_cap_end", "snapshot_presence", "top30_status",
]


def read(path, required):
    data = path.read_bytes()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp949")
    reader = csv.DictReader(StringIO(text))
    missing = set(required) - set(reader.fieldnames or [])
    if missing:
        raise ValueError("{}: missing {}".format(path.name, sorted(missing)))
    return list(reader)


def code(value):
    return value.strip().upper().zfill(6)


def snapshot(day):
    path = BASE / ("krx_" + day.replace("-", "") + ".csv")
    stocks = {}
    for row in read(path, ["종목코드", "종목명", "시장구분", "시가총액"]):
        for column in ("거래일", "거래일자", "조회일자", "기준일", "일자"):
            if row.get(column, "").strip().replace("-", "").replace(".", "") not in {
                    "", day.replace("-", "")}:
                raise ValueError("Unexpected trading date in " + path.name)
        market = MARKETS.get(row["시장구분"].strip().upper())
        if not market:
            continue
        ticker = code(row["종목코드"])
        if not row["종목코드"].strip() or ticker in stocks:
            raise ValueError("Blank or duplicate security code in " + path.name + ": " + ticker)
        cap = int(row["시가총액"].strip().replace(",", ""))
        if cap <= 0:
            raise ValueError("Nonpositive market cap in " + path.name + ": " + ticker)
        stocks[ticker] = dict(name=row["종목명"], market=market, cap=cap)
    counts = Counter(stock["market"] for stock in stocks.values())
    if set(counts) != {"KOSPI", "KOSDAQ"}:
        raise ValueError("Both KOSPI and KOSDAQ are required in " + path.name)
    order = sorted(stocks, key=lambda ticker: (-stocks[ticker]["cap"], ticker))
    for rank, ticker in enumerate(order, 1):
        stocks[ticker]["rank"] = rank
    return stocks


def save(path, fields, data):
    with path.open("x", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        writer.writerows(data)


def main():
    global BASE
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=BASE)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    BASE = args.input
    out_dir = args.output or BASE
    out_dir.mkdir(parents=True, exist_ok=True)
    sectors = {
        code(row["code"]): row["sector"]
        for row in read(Path(__file__).resolve().parents[1] / "preprocessing/sectors/volume_report_sectors.csv", ["code", "sector"])
    }
    before, after = snapshot(START), snapshot(END)
    if before == after:
        raise ValueError("The two snapshots are identical; check download dates")
    rows = []
    for ticker in sorted(before.keys() | after.keys()):
        first, last = before.get(ticker, {}), after.get(ticker, {})
        first_rank, last_rank = first.get("rank"), last.get("rank")
        in_first = first_rank is not None and first_rank <= 30
        in_last = last_rank is not None and last_rank <= 30
        movement = first_rank - last_rank if first and last else None
        if in_first and in_last:
            top = "retained"
        elif in_first:
            top = "exited"
        elif in_last:
            top = "entered"
        else:
            top = "outside"
        rows.append(dict(
            code=ticker, name_start=first.get("name"), name_end=last.get("name"),
            sector=sectors.get(ticker) or "미분류",
            market_start=first.get("market"), market_end=last.get("market"),
            rank_start=first_rank, rank_end=last_rank, rank_gain=movement,
            absolute_rank_move=abs(movement) if movement is not None else None,
            market_cap_start=first.get("cap"), market_cap_end=last.get("cap"),
            snapshot_presence="both" if first and last else "start_only" if first else "end_only",
            top30_status=top,
        ))
    top30 = [row for row in rows if row["top30_status"] != "outside"]
    top30.sort(key=lambda row: (row["rank_end"] is None, row["rank_end"] or row["rank_start"]))
    totals = Counter(row["top30_status"] for row in top30)
    if totals["retained"] + totals["entered"] != 30 or totals["retained"] + totals["exited"] != 30:
        raise ValueError("Top 30 counts do not reconcile")
    by_sector = defaultdict(list)
    for row in rows:
        by_sector[row["sector"]].append(row)
    sector_rows = []
    for sector, members in sorted(by_sector.items()):
        moves = [r["rank_gain"] for r in members if r["snapshot_presence"] == "both"]
        sector_rows.append(dict(
            sector=sector, paired_count=len(moves),
            median_rank_gain=median(moves) if moves else None,
            median_absolute_rank_move=median(map(abs, moves)) if moves else None,
            top30_start=sum(r["rank_start"] is not None and r["rank_start"] <= 30 for r in members),
            top30_end=sum(r["rank_end"] is not None and r["rank_end"] <= 30 for r in members),
        ))
    summary = dict(start=START, end=END, start_count=len(before), end_count=len(after),
                   retained=totals["retained"], entered=totals["entered"], exited=totals["exited"],
                   start_only=len(before.keys() - after.keys()), end_only=len(after.keys() - before.keys()),
                   top30_unclassified=sum(row["sector"] == "미분류" for row in top30))
    output = Path(mkdtemp(prefix="market_cap_ranks_" + datetime.now().strftime("%Y%m%d_%H%M%S_"),
                          dir=str(out_dir)))
    save(output / "summary.csv", list(summary), [summary])
    save(output / "top30_changes.csv", FIELDS, top30)
    save(output / "sector_rank_movement.csv", list(sector_rows[0]), sector_rows)
    save(output / "all_rank_changes.csv", FIELDS, rows)
    print("{}: {} securities | {}: {} securities".format(START, len(before), END, len(after)))
    print("Top 30: {retained} retained | {entered} entered | {exited} exited".format(**summary))
    for row in top30:
        if row["top30_status"] in {"entered", "exited"}:
            print("{} {} {} {} {} -> {} ({})".format(
                row["top30_status"], row["code"], row["name_end"] or row["name_start"], row["sector"],
                row["rank_start"] or "-", row["rank_end"] or "-", row["snapshot_presence"]))
    print(output)


if __name__ == "__main__":
    try:
        main()
    except (OSError, csv.Error, ValueError) as error:
        raise SystemExit("Rank comparison stopped: " + str(error))
