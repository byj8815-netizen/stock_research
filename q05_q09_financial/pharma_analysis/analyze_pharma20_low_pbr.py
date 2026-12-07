"""Follow selected low-PBR stocks using KRX snapshots and available DART filings."""

from collections import defaultdict
import argparse
from pathlib import Path
from zipfile import ZipFile
from io import TextIOWrapper
import csv

from analyze_pharma20_official_events import read, write
from analyze_market_cap_ranks import read as read_krx, code
from analyze_public_financials import DATA, DOWNLOADS, TAGS, filings, prices
import pandas as pd


START = "2024-03-27"
END = "2026-09-02"
ROOT = Path(__file__).resolve().parent
DART = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo="


def market_snapshot(day):
    path = DOWNLOADS / ("krx_" + day.replace("-", "") + ".csv")
    required = ["종목코드", "종가", "시가총액", "상장주식수"]
    return {code(row["종목코드"]): tuple(int(row[field].replace(",", "")) for field in required[1:])
            for row in read_krx(path, required)}


def ending_books(codes):
    archive_path, = DATA.glob("2026_2Q_BS_*.zip")
    values = defaultdict(set)
    with ZipFile(archive_path) as archive:
        for member in archive.namelist():
            with archive.open(member) as stream:
                for row in csv.DictReader(TextIOWrapper(stream, encoding="cp949"), delimiter="\t"):
                    ticker = code(row["종목코드"].strip("[] "))
                    field = TAGS.get(row["항목코드"].strip())
                    if (ticker not in codes or row["결산기준일"] != "2026-06-30"
                            or row["통화"] != "KRW" or field not in {"owner_equity", "equity"}):
                        continue
                    scope = "연결" if "연결" in row["재무제표종류"] else "별도"
                    if (scope, field) not in {("연결", "owner_equity"), ("별도", "equity")}:
                        continue
                    amount = row["당기 반기말"].replace(",", "").strip()
                    if amount.lstrip("-").isdigit():
                        values[ticker, scope, field].add(int(amount))
    return {key: next(iter(amounts)) for key, amounts in values.items() if len(amounts) == 1}


def filing_urls(disclosures):
    urls = {}
    for row in read(disclosures):
        title = row["title"]
        for period, report, cutoff in (("2023-12", "사업보고서", START), ("2026-06", "반기보고서", END)):
            if (title.startswith(report) and title.endswith(f"({period.replace('-', '.')})")
                    and row["day"] < cutoff):
                key = (row["code"], period)
                if key not in urls or row["day"] < urls[key][0]:
                    urls[key] = row["day"], DART + row["id"]
    return urls


def make_rows(names, disclosures=ROOT / "q2_dart_disclosures.csv"):
    first, last = market_snapshot(START), market_snapshot(END)
    balance_2022, balance_2023 = filings(2022), filings(2023)
    balance_end = ending_books(names)
    reports = filing_urls(disclosures)
    close, _ = prices()
    close = close.reindex(columns=names)
    daily = close.pct_change(fill_method=None)
    rows = []
    for ticker, name in names.items():
        start_close, start_cap, start_shares = first.get(ticker, (0, 0, 0))
        end_close, end_cap, end_shares = last.get(ticker, (0, 0, 0))
        start_public, start_url = reports.get((ticker, "2023-12"), ("", ""))
        end_public, end_url = reports.get((ticker, "2026-06"), ("", ""))
        scope = "연결" if (ticker, "연결", "owner_equity") in balance_2023 else "별도"
        equity, net = ("owner_equity", "owner_net") if scope == "연결" else ("equity", "net")
        opening = balance_2022.get((ticker, scope, equity))
        book = balance_2023.get((ticker, scope, equity))
        final_book = balance_end.get((ticker, scope, equity))
        income = balance_2023.get((ticker, scope, net))
        pbr0 = start_cap / book if start_public and start_cap > 0 and book and book > 0 else None
        pbr1 = end_cap / final_book if end_public and end_cap > 0 and final_book and final_book > 0 else None
        roe = (100 * income / ((opening + book) / 2)
               if start_public and opening and opening > 0 and book and book > 0 and income is not None else None)
        raw_return = (end_close / start_close - 1) * 100 if start_close > 0 and end_close > 0 else None
        server_start, server_end = close.loc[START, ticker], close.loc[END, ticker]
        missing_archive = pd.isna(server_start) or pd.isna(server_end)
        archive_conflict = ((pd.notna(server_start) and server_start != start_close)
                            or (pd.notna(server_end) and server_end != end_close))
        jumps = int(daily[ticker].abs().gt(.5).sum())
        share_ratio = end_shares / start_shares if start_shares > 0 and end_shares > 0 else None
        issue = ("시세 없음" if raw_return is None else "서버·KRX 끝점 불일치" if archive_conflict
                 else "일간 50% 초과 등락" if jumps else
                 "상장주식 수 큰 변화" if share_ratio is None or not 2/3 <= share_ratio <= 1.5 else "")
        low = pbr0 is not None and pbr0 < 1
        end_group = ("종료 PBR 미확인" if pbr1 is None else "1 이상" if pbr1 >= 1 else "1 미만 유지") if low else ""
        roe_group = ("미확인" if roe is None else "양수" if roe > 0 else "음수" if roe < 0 else "0") if low else ""
        rows.append(dict(code=ticker, name=name, scope=scope if start_public else "",
                         start_cap=start_cap or None, start_book=book if start_public else None,
                         end_cap=end_cap or None, end_book=final_book if end_public and start_public else None,
                         start_pbr=pbr0, end_pbr=pbr1 if start_public else None, start_roe_pct=roe,
                         low_pbr=low, roe_group=roe_group, end_group=end_group,
                         start_close_krx=start_close or None, end_close_krx=end_close or None,
                         missing_server_endpoint=bool(missing_archive),
                         raw_return_pct=raw_return, screened_return_pct=raw_return if not issue else None,
                         return_review=issue, share_ratio=share_ratio, jumps=jumps,
                         start_report_date=start_public, start_report_url=start_url,
                         end_report_date=end_public, end_report_url=end_url))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calendar", type=Path, default=ROOT / "pharma20_earnings_public_dates.csv")
    parser.add_argument("--disclosures", type=Path, default=ROOT / "q2_dart_disclosures.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "pharma20_low_pbr_results.csv")
    args = parser.parse_args()
    names = {r["code"]: r["name"] for r in read(args.calendar)}
    if not names:
        raise SystemExit("Empty stock universe.")
    rows = make_rows(names, args.disclosures)
    frame = pd.DataFrame(rows)
    low = frame[frame["low_pbr"]]
    eligible = int(frame.start_pbr.notna().sum())
    print(f"PBR available: {eligible}/{len(rows)} | low PBR: {len(low)}/{eligible}")
    display = ["name", "start_pbr", "start_roe_pct", "end_pbr", "end_group",
               "raw_return_pct", "screened_return_pct", "return_review"]
    print(low[display].to_string(index=False))
    print(low.groupby("roe_group").screened_return_pct.agg(["size", "count", "median"]).to_string())
    write(args.output, list(rows[0]), rows)


if __name__ == "__main__":
    main()
