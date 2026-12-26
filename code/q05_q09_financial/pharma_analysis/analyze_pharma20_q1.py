"""Q1: archived pharmaceutical margins and subsequent stock returns."""
import csv
import gzip
from pathlib import Path
from tempfile import mkdtemp
from statistics import correlation
import math

UNIVERSE = """207940,삼성바이오로직스
068270,셀트리온
0126Z0,삼성에피스홀딩스
326030,SK바이오팜
128940,한미약품
000100,유한양행
000250,삼천당제약
008930,한미사이언스
009420,한올바이오파마
302440,SK바이오사이언스
310210,보로노이
141080,리가켐바이오
068760,셀트리온제약
237690,에스티팜
006280,녹십자
086450,동국제약
039200,오스코텍
195940,HK이노엔
069620,대웅제약
003090,대웅"""
companies = dict(line.split(",", 1) for line in UNIVERSE.splitlines())
root = Path.home() / "stock_analysis"
fin = root / "financial_history_full_v1"
prices = root / "full_volume_research/volume_recovery_analysis_kph9z2kz/krx_volume"
cutoff = "2026-06-30"
end = "2026-09-02"

def rows(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)

def number(value):
    try:
        x = float(value.strip().replace(",", "").rstrip("%"))
        return x if math.isfinite(x) else None
    except (ValueError, AttributeError):
        return None

dates = sorted(r["date"] for r in rows(fin / "coverage.csv"))
price_dates = sorted(r["date"] for r in rows(prices / "collection_quality.csv")
                     if r["usable"].strip().lower() == "true" and cutoff < r["date"] <= end)
if len(dates) != 550 or len(set(dates)) != 550 or not price_dates or price_dates[-1] != end:
    raise SystemExit("Incomplete saved calendar.")
start = price_dates[0]
margins = {}
for date in reversed([d for d in dates if "2026-01-01" <= d <= cutoff]):
    observed = {}
    for r in rows(fin / "daily_financial" / (date + ".csv.gz")):
        key = (r["code"], r["period_end_month"])
        if (key[0] in companies and key[1] in {"2024-12", "2025-12"}
            and key not in margins and r["scope"] == "annual"
            and r["metric"] == "operating_margin" and r["kind"] == "unmarked"):
            value = number(r["raw_value"])
            if value is not None:
                observed.setdefault(key, set()).add(value)
    margins.update({key: (date, values) for key, values in observed.items()})
    if len(margins) == 2 * len(companies):
        break

quotes = {}
for date in price_dates:
    folder = prices / "daily_shards"
    for r in rows(folder / (date + ".csv")):
        code = r["code"]
        if (code in companies and r["trading_date"] == date
            and r["status"] in {"TRADED_VALID", "ZERO_VOLUME_NO_TRADE"}):
            close = number(r["close"])
            if close is not None and close > 0:
                key = (date, code)
                if key in quotes and quotes[key] != close:
                    raise ValueError(f"Conflicting close: {date}, {code}")
                quotes[key] = close

results = []
for code, name in companies.items():
    pair = [margins.get((code, year), ("", set())) for year in ("2024-12", "2025-12")]
    m24, m25 = [next(iter(values)) if len(values) == 1 else None for _, values in pair]
    first, last = (quotes.get((day, code)) for day in (start, end))
    delta = m25 - m24 if None not in (m24, m25) else None
    daily = [quotes.get((day, code)) for day in price_dates]
    jump = any(a is not None and b is not None and abs(b/a-1) > .5 for a,b in zip(daily, daily[1:]))
    reason = []
    if delta is None:
        reason.append("연간 이익률 누락 또는 충돌")
    elif pair[0][0] != pair[1][0]:
        reason.append("두 연도 관측일이 다름")
    if first is None or last is None:
        reason.append("기준일 또는 종료일 종가 누락")
    if jump:
        reason.append("일별 종가 50% 초과 변동 검토")
    ret = (last / first - 1) * 100 if first is not None and last is not None else None
    results.append([code,name,pair[0][0],pair[1][0],m24,m25,delta,start,end,first,last,ret,", ".join(reason)])

def ranks(values):
    ordered = sorted(values)
    positions = {}
    for index, value in enumerate(ordered, 1):
        positions.setdefault(value, []).append(index)
    return [sum(positions[x])/len(positions[x]) for x in values]

def spearman(records, field):
    if len(records) < 3:
        return None
    x, y = ranks([r[field] for r in records]), ranks([r[11] for r in records])
    return correlation(x,y) if len(set(x)) > 1 and len(set(y)) > 1 else None

out = Path(mkdtemp(prefix="pharma20_q1_", dir=root))
with (out / "q1_stocks.csv").open("w", encoding="utf-8-sig", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(["code","name","snapshot_2024","snapshot_2025","margin_2024_pct","margin_2025_pct",
                     "margin_change_pp","start","end","start_close","end_close","return_pct","review"])
    writer.writerows(results)

valid = [r for r in results if not r[-1]]
summary = [("이익률 수준",len(valid),spearman(valid,5)),
           ("이익률 개선 폭",len(valid),spearman(valid,6))]
with (out / "q1_summary.csv").open("w", encoding="utf-8-sig", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(["비교","종목수","스피어만 순위상관"])
    writer.writerows(summary)
print(f"{start} ~ {end} | 20종목 중 {len(valid)}종목 비교")
for label,count,rho in summary:
    print(label, "산출 불가" if rho is None else f"{rho:+.3f}")
for r in results:
    if r[-1]:
        print(r[1], r[-1])
print(out)