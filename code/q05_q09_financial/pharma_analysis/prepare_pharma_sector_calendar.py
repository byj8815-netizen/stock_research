"""Expand the earnings calendar to all stock codes labeled 제약 in the saved mapping."""

from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
import re

from analyze_pharma20_official_events import read, write


ROOT = Path(__file__).resolve().parent
PERIODS = ("2024-03", "2024-06", "2024-09", "2024-12", "2025-03",
           "2025-06", "2025-09", "2025-12", "2026-03", "2026-06")
END_DAY = {"03": "31", "06": "30", "09": "30", "12": "31"}
URL = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo="


def build(mapping, originals, disclosures):
    codes = {r["code"] for r in mapping if r["sector"] == "제약"}
    if not codes:
        raise ValueError("The saved sector mapping has no 제약 rows.")
    known = {(r["code"], r["period"]): r for r in originals}
    names = {r["code"]: r["name"] for r in disclosures}
    filings = defaultdict(list)
    regular = defaultdict(list)
    for r in disclosures:
        filings[r["code"]].append(r)
        report = re.fullmatch(r"(?:분기|반기|사업)보고서\s*\((\d{4})\.(\d{2})\)", r["title"])
        if report:
            regular[r["code"], "-".join(report.groups())].append(r)
    fields = list(originals[0])
    rows, review = [], []
    for code in sorted(codes):
        for period in PERIODS:
            key = code, period
            name = names.get(code, code)
            filing = min(regular[key], key=lambda v: (v["day"], v["id"]), default=None)
            close = date.fromisoformat(f"{period}-{END_DAY[period[-2:]]}")
            end = (close + timedelta(days=90 if period.endswith("-12") else 55)).isoformat()
            if filing:
                end = min(end, filing["day"])
            preliminary = [v for v in filings[code] if close.isoformat() < v["day"] <= end and
                           ("잠정" in v["title"] or ("손익구조" in v["title"] and period.endswith("-12")))]
            for v in preliminary:
                review.append(dict(code=code, name=name, period=period, candidate_date=v["day"],
                                   title=v["title"], source=URL + v["id"]))
            if key in known:
                rows.append(known[key].copy())
                continue
            item = dict.fromkeys(fields, "")
            item.update(code=code, name=name, period=period, evidence_type="공개일 미확인")
            if filing:
                item.update(earliest_documented_quarter_release_date=filing["day"],
                            evidence_type="정기보고서", official_filing_url=URL + filing["id"],
                            filing_title=filing["title"], notes="정기보고서 접수일. 더 이른 발표일은 미검증.",
                            release_date_status="정기보고서 접수일 확인")
            rows.append(item)
    return fields, rows, review


def main():
    from analyze_market_cap_ranks import read as read_krx

    downloads = Path.home() / "Downloads"
    display_names = {}
    for day in ("20240327", "20260902"):
        archive = downloads / f"krx_{day}.csv"
        if archive.is_file():
            display_names.update({r["종목코드"]: r["종목명"] for r in
                                  read_krx(archive, ["종목코드", "종목명"])})
    fields, rows, review = build(
        list(read(ROOT / "volume_report_sectors.csv")),
        list(read(ROOT / "pharma20_earnings_public_dates.csv")),
        list(read(ROOT / "pharma_sector_dart_disclosures.csv")),
    )
    for row in rows + review:
        row["name"] = display_names.get(row["code"], row["name"])
    verified_path = ROOT / "pharma_sector_preliminary_verified.csv"
    if verified_path.is_file():
        dated = defaultdict(list)
        for row in read(verified_path):
            if row["status"] != "dated_profit":
                continue
            first, last = date.fromisoformat(row["first"]), date.fromisoformat(row["last"])
            period = last.isoformat()[:7]
            if (period in PERIODS and first.year == last.year and first.month == last.month - 2
                    and first.day == 1 and str(last.day) == END_DAY[period[-2:]]
                    and last.isoformat() < row["filing_date"]):
                dated[row["code"], period].append(row)
        for row in rows:
            if row["evidence_type"] == "설립 전":
                continue
            verified = min(dated[row["code"], row["period"]],
                           key=lambda v: (v["filing_date"], v["source"]), default=None)
            if verified is None:
                continue
            previous = row["earliest_documented_quarter_release_date"]
            if previous and previous <= verified["filing_date"] and row["evidence_type"] == "분기 실적 공개":
                continue
            if previous and previous < verified["filing_date"]:
                continue
            row.update(earliest_documented_quarter_release_date=verified["filing_date"],
                       evidence_type="분기 실적 공개", matched_exchange_filing_time_kst="",
                       official_filing_url=verified["source"], filing_title=verified["title"],
                       notes="전자공시 본문에서 해당 분기 영업이익 공개 확인. 공시 시각 미확인.",
                       release_date_status="분기 실적 공개일 확인")
    write(ROOT / "pharma_sector_calendar.csv", fields, rows)
    write(ROOT / "pharma_sector_preliminary_review.csv",
          ["code", "name", "period", "candidate_date", "title", "source"], review)
    print("Stocks:", len({r["code"] for r in rows}), "| stock-quarters:", len(rows))
    print(dict(Counter(r["evidence_type"] for r in rows)))
    print("Preliminary candidate rows:", len(review))


if __name__ == "__main__":
    main()
