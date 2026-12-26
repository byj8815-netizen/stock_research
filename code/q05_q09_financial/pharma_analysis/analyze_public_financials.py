"""Analyze public OpenDART filings against the saved stock panel."""

import base64
import csv
import gzip
from html import escape
from io import TextIOWrapper
import json
import os
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np
import pandas as pd

import analyze_market_cap_ranks as ranks


HERE = Path(__file__).resolve().parent
DOWNLOADS = Path(os.environ["USERPROFILE"]) / "Downloads"
DATA = HERE / "dart_research_data"
TAGS = {
    "ifrs-full_Revenue": "revenue", "dart_OperatingIncomeLoss": "op",
    "ifrs-full_OperatingProfitLoss": "op", "ifrs-full_ProfitLoss": "net",
    "ifrs-full_ProfitLossAttributableToOwnersOfParent": "owner_net",
    "ifrs-full_Equity": "equity", "ifrs-full_EquityAttributableToOwnersOfParent": "owner_equity",
    "ifrs-full_Liabilities": "debt",
}
FINANCE = {"은행", "증권", "생명보험", "손해보험", "기타금융", "금융"}


def filings(year):
    accounts = {}
    for path in DATA.glob(f"{year}_4Q_*.zip"):
        with ZipFile(path) as archive:
            for member in archive.namelist():
                if not any(mark in member for mark in ("_01_", "_02_", "_03_")):
                    continue
                with archive.open(member) as file:
                    reader = csv.reader(TextIOWrapper(file, encoding="cp949", errors="replace"), delimiter="\t")
                    header = [value.strip() for value in next(reader)]
                    if header.count("당기") != 1:
                        continue
                    col = header.index("당기")
                    for row in reader:
                        if len(row) <= col or row[7] != f"{year}-12-31" or row[9] != "KRW":
                            continue
                        metric = TAGS.get(row[10].strip())
                        if not metric:
                            continue
                        code = row[1].strip("[] ")
                        if not re.fullmatch(r"[0-9][A-Z0-9]{5}", code):
                            continue
                        try:
                            value = int(row[col].replace(",", "").strip())
                        except ValueError:
                            continue
                        scope = "연결" if "연결" in row[0] else "별도"
                        accounts.setdefault((code, scope, metric), set()).add(value)
    return {(code, scope, metric): next(iter(values))
            for (code, scope, metric), values in accounts.items() if len(values) == 1}


def ratios(fin, codes):
    data = []
    for code in codes:
        row = {"code": code}
        scopes = ("연결", "별도")
        for scope in scopes:
            get = lambda name: fin.get((code, scope, name), np.nan)
            if get("revenue") > 0 and pd.notna(get("op")):
                row["margin"] = get("op") / get("revenue") * 100
                row["margin_scope"] = scope
                break
        for scope in scopes:
            get = lambda name: fin.get((code, scope, name), np.nan)
            if get("equity") > 0 and get("debt") >= 0:
                row["debt"] = get("debt") / get("equity") * 100
                row["book"] = get("owner_equity") if scope == "연결" else get("equity")
                net = get("owner_net") if scope == "연결" else get("net")
                if row["book"] > 0:
                    row["roe"] = net / row["book"] * 100
                break
        data.append(row)
    return pd.DataFrame(data).set_index("code")


def prices():
    html = (DOWNLOADS / "volume_price_lead_lag.html").read_bytes()
    pack = re.search(rb'const M=(.*?), PACK="([^"]+)";', html)
    meta = json.loads(pack[1])
    codes = [row[0] for row in meta["stocks"]]
    dates = meta["dates"]
    panel = np.frombuffer(gzip.decompress(base64.b64decode(pack[2])), dtype="<f4")
    close, volume = (pd.DataFrame(x.T, index=dates, columns=codes)
                     for x in panel.reshape(len(codes), 2, len(dates)).transpose(1, 0, 2))
    ret = close.pct_change(fill_method=None)
    bad = ret.abs().gt(.5) | ((volume.eq(0) | volume.shift().eq(0)) & ret.abs().gt(1e-10))
    return close, ret.mask(bad)


def html_table(frame):
    return frame.to_html(index=False, border=0, float_format=lambda f: f"{f:+.2f}", na_rep="—")


def spearman(x, y):
    pair = pd.concat([x, y], axis=1).dropna().rank()
    return pair.iloc[:, 0].corr(pair.iloc[:, 1])


def bars(items, unit=""):
    bound = max((abs(value) for _, value in items if np.isfinite(value)), default=1) or 1
    rows = []
    for label, value in items:
        if not np.isfinite(value):
            continue
        y = 25 + 32 * len(rows)
        end = 490 + 210 * value / bound
        color = "#147260" if value >= 0 else "#b45134"
        rows.append(f'<text x="250" y="{y+4}" text-anchor="end">{escape(label)}</text>'
                    f'<rect x="{min(end,490):.1f}" y="{y-8}" width="{abs(end-490):.1f}" height="16" fill="{color}"/>'
                    f'<text x="{end+(8 if value>=0 else -8):.1f}" y="{y+4}" '
                    f'text-anchor="{"start" if value>=0 else "end"}">{value:+.2f}{unit}</text>')
    height = 34 + 32 * len(rows)
    return (f'<svg viewBox="0 0 850 {height}" role="img" aria-label="결과 비교">'
            f'<line x1="490" x2="490" y1="6" y2="{height-8}"/>{"".join(rows)}</svg>')


def event_chart(events):
    high = max(events["시장대비수익률"].abs()) or 1
    paths = []
    for (_, frame), color in zip(events.groupby("분기"), ("#147260", "#b45134")):
        points = " ".join(f"{60+32*(day+10)},{83-62*r/high:.1f}"
                          for day, r in zip(frame["거래일"], frame["시장대비수익률"]))
        paths.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="3"/>')
    return ('<svg viewBox="0 0 760 175" role="img" aria-label="발표 전후 시장 대비 수익률">'
            '<line x1="60" x2="700" y1="83" y2="83"/><line x1="380" x2="380" y1="10" y2="145"/>'
            + "".join(paths) + '<text x="60" y="168">−10일</text><text x="360" y="168">발표일</text>'
            '<text x="675" y="168">+10일</text><text x="10" y="86">0%</text>'
            f'<text x="10" y="23">{high:.1f}%</text><text x="10" y="145">−{high:.1f}%</text></svg>')


def slide(number, title, content, foot):
    return (f'<section class="slide study-detail"><div class="kicker">재무제표 질문 {number}</div>'
            f'<h2>{escape(title)}</h2>{content}<footer>{foot}</footer></section>')


def main():
    close, returns = prices()
    codes = close.columns
    assert (len(close), len(codes)) == (550, 2586)
    sectors = pd.read_csv(HERE / "volume_report_sectors.csv", dtype={"code": str}).set_index("code")["sector"]
    sectors.name = "sector"
    base, following, end = (ratios(filings(year), codes) for year in (2022, 2023, 2025))
    assert base.loc["005930", "margin"] > 10 and following.loc["005930", "margin"] < 4
    panel = pd.concat([base, sectors, following["margin"].rename("margin23")], axis=1).loc[codes]
    panel["margin_delta"] = panel["margin23"] - panel["margin"]
    panel.loc[panel["margin_scope"].ne(following["margin_scope"].reindex(panel.index)), "margin_delta"] = np.nan
    # Fix a shared formation date after the reporting year closed.
    start = close.loc["2024-07-01":].iloc[0]
    panel["price_return"] = (close.iloc[-1] / start - 1) * 100
    usable = panel.dropna(subset=["sector", "margin23", "margin_delta", "price_return"])
    usable = usable.loc[~usable.sector.isin(FINANCE)]
    grouped = usable.groupby("sector")
    industry = grouped[["margin23", "margin_delta", "price_return"]].median()
    industry["n"] = grouped.size()
    industry = industry.loc[industry.n.ge(5)]
    all_margin = spearman(industry["margin23"], industry["price_return"])
    improvement = spearman(industry["margin_delta"], industry["price_return"])
    within = pd.Series({name: spearman(g.margin23, g.price_return) for name, g in grouped if len(g) >= 5})
    margin_rows = pd.DataFrame([
        ["업종별 2023년 영업이익률 중앙값", all_margin, len(industry)],
        ["업종별 2022년 대비 이익률 개선 폭", improvement, len(industry)],
        ["업종 안 종목 간 상관의 중앙값", within.median(), within.count()],
    ], columns=["비교", "순위 상관", "업종 수"])
    market = returns.mean(axis=1)
    shock = market.le(market.quantile(.1))
    ordinary = market.abs().lt(market.abs().quantile(.9)) & ~shock
    debt = panel.dropna(subset=["debt", "sector"])
    debt = debt.loc[~debt.sector.isin(FINANCE)]
    eligible = debt.groupby("sector").size()
    eligible = eligible[eligible.ge(5)].index
    selected = debt.loc[debt.sector.isin(eligible)]
    returns_by_sector = pd.DataFrame({
        label: returns[members.index].mean(axis=1)
        for label, members in selected.groupby("sector")
    })
    volatility = pd.DataFrame({"debt_2022": selected.groupby("sector").debt.median(),
                               "down_vol": returns_by_sector.loc[shock].std() * 100,
                               "ordinary_vol": returns_by_sector.loc[ordinary].std() * 100})
    rho_shock = spearman(volatility.debt_2022, volatility.down_vol)
    rho_normal = spearman(volatility.debt_2022, volatility.ordinary_vol)
    ranks.BASE = DOWNLOADS
    caps = pd.DataFrame({
        day: {code: stock["cap"] for code, stock in ranks.snapshot(day).items()}
        for day in (ranks.START, ranks.END)
    })
    pbr = pd.concat([base["book"].rename("book_start"), end["book"].rename("book_end"),
                     base["roe"], sectors, caps], axis=1).loc[codes]
    pbr["start_proxy"] = pbr[ranks.START] / pbr.book_start.where(pbr.book_start.gt(0))
    pbr["end_proxy"] = pbr[ranks.END] / pbr.book_end.where(pbr.book_end.gt(0))
    endpoint_quotes = {}
    for day in (ranks.START, ranks.END):
        path = DOWNLOADS / ("krx_" + day.replace("-", "") + ".csv")
        endpoint_quotes[day] = pd.DataFrame.from_dict({
            ranks.code(r["종목코드"]): [int(r[k].replace(",", "")) if r[k].replace(",", "").isdigit() else np.nan
                                    for k in ("종가", "상장주식수")]
            for r in ranks.read(path, ["종목코드", "종가", "상장주식수"])
        }, orient="index", columns=["close", "shares"])
    quote_start, quote_end = (endpoint_quotes[day].reindex(pbr.index) for day in (ranks.START, ranks.END))
    shares_ratio = quote_end.shares / quote_start.shares
    pbr["major_share_change"] = shares_ratio.notna() & ~shares_ratio.between(2/3, 1.5)
    pbr["return"] = ((quote_end.close / quote_start.close - 1) * 100).where(
        quote_start.close.gt(0) & quote_end.close.gt(0) & ~pbr.major_share_change)
    low = pbr.loc[pbr.start_proxy.between(0, 1, inclusive="neither")].copy()
    groups = [("ROE 양수", low.roe.gt(0)), ("ROE 음수", low.roe.lt(0))]
    pbr_rows = pd.DataFrame([(name, int(mask.sum()), low.loc[mask, "return"].count(),
                              low.loc[mask, "return"].median()) for name, mask in groups],
                            columns=["시작 시점 ROE", "종목", "수익률 확인", "수익률 중앙값(%)"])
    counts = [low.end_proxy.ge(1).sum(), low.end_proxy.lt(1).sum(), low.end_proxy.isna().sum()]
    pbr_sectors = low.sector.fillna("미분류").value_counts().head(3)
    events, errors = [], []
    for period, day, actual, estimates in [
        ("2024년 4분기", "2025-01-23", 80828, [80977, 80758, 80360, 80000]),
        ("2025년 4분기", "2026-01-28", 191696, [142785, 146223, 148435, 160620]),
    ]:
        t = close.index.get_loc(day)
        window = returns.iloc[t-10:t+11]["000660"]
        benchmark = market.reindex(window.index)
        if window.isna().any() or benchmark.isna().any():
            raise ValueError("Incomplete earnings window: " + day)
        abnormal = (1 + window) / (1 + benchmark)
        cumulative = abnormal.cumprod() / abnormal.iloc[:10].prod() - 1
        events.extend((period, day, offset, float(value)*100)
                      for offset, value in zip(range(-10, 11), cumulative))
        errors.append((period, " → ".join(f"{v:,}" for v in estimates), actual, actual-estimates[-1]))
    event_table = pd.DataFrame(events, columns=["분기", "발표일", "거래일", "시장대비수익률"])
    error_table = pd.DataFrame(errors, columns=["분기", "발표 전 추정치 경로", "실제치(억 원)", "마지막 추정 오차(억 원)"])
    target = HERE / "financial_research_results"
    target.mkdir(exist_ok=True)
    for name, frame in [("margin_stock", usable), ("margin_sector", industry), ("debt_volatility", volatility),
                        ("low_pbr_proxy", low), ("earnings_event_pilot", event_table), ("forecast_error_pilot", error_table)]:
        frame.to_csv(target / (name + ".csv"), encoding="utf-8-sig")
    preview = event_table.loc[event_table["거래일"].isin([-10, 0, 1, 5, 10])]
    event_points = preview.pivot(index="분기", columns="거래일", values="시장대비수익률").reset_index()
    pbr_text = ", ".join(f"{name} {count}개" for name, count in pbr_sectors.items())
    source = '자료 · <a href="https://opendart.fss.or.kr/disclosureinfo/fnltt/dwld/main.do">OpenDART 재무정보</a>'
    ir = ('공식 발표 · <a href="https://news.skhynix.co.kr/business-results-2024/">2024년</a> · '
          '<a href="https://news.skhynix.co.kr/2025-business-results/">2025년</a>')
    slides = [
        slide(1, "영업이익률과 이후 주가 수익률", bars(list(zip(margin_rows["비교"], margin_rows["순위 상관"]))) + html_table(margin_rows) +
              '<p>이익률 개선 폭의 상관이 수준의 상관보다 높았지만, 두 값 모두 0에 가까웠다.</p>',
              f"12월 결산, 비교 종목 5개 이상인 {len(industry)}개 업종. 2023년 영업이익률 및 2022년 대비 개선 폭과 2024년 7월 첫 거래일 이후 종가 수익률의 스피어만 상관이다. 업종별 종목 중앙값을 사용했다. {source}"),
        slide(2, "실적 발표 전후 10거래일", '<p>SK하이닉스 2024년 4분기(녹색), 2025년 4분기(주황). 발표 직전 종가 기준 시장 대비 누적 변화.</p>'+event_chart(event_table)+html_table(event_points),
              f"왼쪽 열의 −10과 나머지 열은 발표일 기준 거래일이다. 전체 ±10거래일은 결과 CSV에 저장했다. 표본 두 건에서 시장 전체의 반응 종료일을 확정할 수 없다. {ir}"),
        slide(3, "발표 전 영업이익 추정치는 얼마나 빗나갔나", bars([(row[0], row[3]) for row in errors], "억 원") + html_table(error_table),
              f"SK하이닉스 표본. 오차는 실제치에서 발표 전 마지막으로 저장된 추정치를 뺀 값이다. 추정치 단위와 연결 기준은 원본에서 최종 확인이 필요하다. 업종별 분포에는 다른 종목의 과거 추정치가 필요하다. {ir}"),
        slide(4, "부채비율과 업종 변동성", bars([("보통 날",rho_normal),("시장 하위 10% 날",rho_shock)])+html_table(pd.DataFrame([
              ["보통 날", int(ordinary.sum()), rho_normal], ["시장 하위 10% 날", int(shock.sum()), rho_shock]
              ], columns=["구간", "일수", "업종 부채비율과 변동성의 순위 상관"])),
              f"2022년 말 부채비율 중앙값과 이후 업종 일간 수익률 표준편차를 {len(volatility)}개 업종에서 비교했다. 시장 기준은 전체 유효 종목 동일비중 수익률이다. 분모인 자기자본이 양수인 기업을 사용했다. {source}"),
        slide(5, "시가총액과 장부자본으로 본 저평가 후보", f"<p>시작일 시총/장부자본이 1 미만인 종목 {len(low):,}개. 종목 수 상위 업종은 {escape(pbr_text)}.</p>"+bars(list(pbr_sectors.items()), "개")+html_table(pbr_rows)+
              f"<p>종료일 1 이상 {counts[0]}개 · 1 미만 {counts[1]}개 · 미확인 {counts[2]}개</p>",
              f"시총/2022·2025년 말 지배주주 자본(별도 기업은 자기자본)은 공식 PBR과 다를 수 있다. ROE는 2022년 순이익/기말자본이다. KRX 종가 수익률 비교에서 상장주식수가 큰 폭으로 변한 저PBR 후보 {low.major_share_change.sum()}개를 따로 표시했다. {source}"),
    ]
    original = (HERE / "first_presentation_market_analysis.html").read_text(encoding="utf-8")
    assert "</main>" in original
    result = HERE / "first_presentation_with_financials.html"
    result.write_text(original.replace("</main>", "\n".join(slides) + "\n</main>", 1), encoding="utf-8")
    print(margin_rows.to_string(index=False))
    print(f"Debt: {len(volatility)} sectors | ordinary {rho_normal:+.3f} | down {rho_shock:+.3f}")
    print(f"Low proxy: {len(low)} | transitions {counts}")
    print(pbr_rows.to_string(index=False))
    print(event_points.to_string(index=False))
    print(result)


if __name__ == "__main__":
    main()
