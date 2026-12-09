#!/usr/bin/env python3
"""Build a sector return panel and a standalone dispersion report."""

from argparse import ArgumentParser
import csv
from collections import Counter
from datetime import datetime
from html import escape
from pathlib import Path
from tempfile import mkdtemp

import numpy as np
import pandas as pd


HOME = Path.home()
INPUT = HOME / "stock_analysis/full_volume_research/volume_recovery_analysis_kph9z2kz/krx_volume"
SECTORS = Path(__file__).resolve().parents[1] / "preprocessing/sectors/volume_report_sectors.csv"
MIN_STOCKS = 5
WINDOW = 60


def read(path):
    return pd.read_csv(path, dtype={"code": str}, encoding="utf-8-sig", low_memory=False)


def sector_panel():
    quality = read(INPUT / "collection_quality.csv")
    dates = sorted(quality.loc[quality["usable"].astype(str).str.lower().eq("true"), "date"])
    if len(dates) != 550 or len(set(dates)) != 550 or (dates[0], dates[-1]) != ("2024-03-27", "2026-09-02"):
        raise ValueError("Expected the verified 550-session study calendar")
    mapping = read(SECTORS).dropna(subset=["sector"])
    if mapping["code"].duplicated().any():
        raise ValueError("Duplicate codes in sector mapping")
    frames = []
    for day in dates:
        frame = read(INPUT / "daily_shards" / (day + ".csv"))
        frame = frame.loc[
            frame["collection_date"].eq(day) & frame["trading_date"].eq(day)
            & frame["status"].isin(["TRADED_VALID", "ZERO_VOLUME_NO_TRADE"]),
            ["code", "market", "close", "volume"],
        ].copy()
        frame["market"] = frame["market"].str.strip().str.upper()
        frame = frame.loc[frame["market"].isin(["코스피", "코스닥", "KOSPI", "KOSDAQ", "KOSDAQ GLOBAL"])]
        frame["date"] = day
        frames.append(frame.drop(columns="market"))
    stocks = pd.concat(frames, ignore_index=True)
    stocks["code"] = stocks["code"].str.strip().str.upper().str.zfill(6)
    if stocks.duplicated(["date", "code"]).any():
        raise ValueError("Duplicate daily stock quote")
    stocks[["close", "volume"]] = stocks[["close", "volume"]].apply(pd.to_numeric, errors="coerce")
    stocks = stocks.loc[np.isfinite(stocks["close"]) & np.isfinite(stocks["volume"])
                        & stocks["close"].gt(0) & stocks["volume"].ge(0)].copy()
    stocks["session"] = stocks["date"].map({day: i for i, day in enumerate(dates)})
    stocks = stocks.sort_values(["code", "session"])
    by_stock = stocks.groupby("code", sort=False)
    previous = by_stock["close"].shift()
    prior_volume = by_stock["volume"].shift()
    consecutive = stocks["session"].sub(by_stock["session"].shift()).eq(1)
    change = stocks["close"].div(previous).sub(1)
    discontinuity = consecutive & (
        change.abs().gt(0.5)
        | ((stocks["volume"].eq(0) | prior_volume.eq(0)) & change.abs().gt(1e-10))
    )
    returns = stocks.loc[consecutive & ~discontinuity, ["code", "date"]].copy()
    returns["return"] = change.loc[returns.index]
    returns = returns.merge(mapping[["code", "sector"]], on="code", how="left", validate="many_to_one")
    unmapped = int(returns["sector"].isna().sum())
    daily = (returns.dropna(subset=["sector"]).groupby(["date", "sector"])["return"]
             .agg(daily_return="mean", stock_count="size").reset_index())
    returns_wide = daily.pivot(index="date", columns="sector", values="daily_return").reindex(dates[1:])
    counts = daily.pivot(index="date", columns="sector", values="stock_count").reindex(dates[1:]).fillna(0)
    included = counts.ge(MIN_STOCKS).all()
    if included.sum() < 2:
        raise ValueError("Fewer than two sectors have sufficient coverage across the full period")
    daily["in_fixed_cohort"] = daily["sector"].map(included)
    coverage = pd.DataFrame({"included": included, "minimum_daily_stocks": counts.min(),
                             "median_daily_stocks": counts.median(),
                             "sessions_meeting_minimum": counts.ge(MIN_STOCKS).sum()})
    return dates, daily, returns_wide.loc[:, included], coverage, int(discontinuity.sum()), unmapped


def dispersion(dates, daily):
    index = (1 + daily).cumprod()
    start = pd.DataFrame(1.0, index=[dates[0]], columns=index.columns)
    index = pd.concat([start, index])
    net = index - 1
    cumulative_squared = net.sub(net.mean(axis=1), axis=0).pow(2)
    rolling = np.expm1(np.log1p(daily).rolling(WINDOW, min_periods=WINDOW).sum())
    rolling_squared = rolling.sub(rolling.mean(axis=1), axis=0).pow(2)
    table = pd.DataFrame({
        "cumulative_variance": cumulative_squared.mean(axis=1),
        "cumulative_std": cumulative_squared.mean(axis=1).pow(.5),
        "rolling_60_variance": rolling_squared.mean(axis=1, skipna=False),
        "rolling_60_std": rolling_squared.mean(axis=1, skipna=False).pow(.5),
    })
    available = rolling_squared.dropna()
    first = available.head(WINDOW)
    last = available.tail(WINDOW)
    sectors = pd.DataFrame({
        "cumulative_return": net.iloc[-1],
        "end_cumulative_variance_share": cumulative_squared.iloc[-1].div(cumulative_squared.iloc[-1].sum()),
        "early_rolling_variance_contribution": first.mean() / len(index.columns),
        "late_rolling_variance_contribution": last.mean() / len(index.columns),
    })
    sectors["rolling_variance_contribution_change"] = (
        sectors["late_rolling_variance_contribution"] - sectors["early_rolling_variance_contribution"])
    early_std = float(first.mean(axis=1).pow(.5).mean())
    late_std = float(last.mean(axis=1).pow(.5).mean())
    return index, table, sectors, early_std, late_std, (first.index[0], first.index[-1]), (last.index[0], last.index[-1])


def pct(value):
    return "{:+.2f}%".format(value * 100)


def chart(series, label, dates):
    width, height = 850, 270
    values = np.array(list(series), dtype=float) * 100
    finite = np.flatnonzero(np.isfinite(values))
    high = max(float(values[finite].max()), 0.1)
    bottom = 222
    x = lambda i: 58 + 755 * i / (len(values) - 1)
    y = lambda value: bottom - 190 * value / high
    path = " ".join("{:.1f},{:.1f}".format(x(i), y(values[i])) for i in finite)
    grid = "".join(
        '<line x1="58" x2="813" y1="{y:.1f}" y2="{y:.1f}"/><text x="50" y="{t:.1f}" text-anchor="end">{v:.1f}</text>'
        .format(y=y(v), t=y(v) + 4, v=v)
        for v in np.linspace(0, high, 5)
    )
    labels = "".join('<text x="{:.1f}" y="249" text-anchor="middle">{}</text>'.format(x(i), escape(dates[i]))
                     for i in [0, len(dates) // 2, len(dates) - 1])
    return ('<svg viewBox="0 0 {} {}" role="img" aria-label="{}">{}'
            '<polyline points="{}" fill="none" stroke="#137260" stroke-width="2.6"/>{}</svg>'
            .format(width, height, label, grid, path, labels))


def html_report(path, dates, table, sectors, coverage, early, late, early_period, late_period, excluded, unmapped):
    direction = "벌어졌다" if late > early else "좁혀졌다" if late < early else "같았다"
    ranked = sectors.sort_values("cumulative_return", ascending=False)
    top = ranked.sort_values("end_cumulative_variance_share", ascending=False).head(5)
    drivers = ranked.sort_values("rolling_variance_contribution_change", ascending=late < early).head(5)
    cells = "".join(
        "<tr><td>{}</td><td>{}</td><td>{:.0f}</td><td>{:.1f}%</td></tr>".format(
            escape(name), pct(row.cumulative_return), coverage.loc[name, "median_daily_stocks"],
            row.end_cumulative_variance_share * 100)
        for name, row in ranked.iterrows())
    drivers_cells = "".join(
        "<li>{} <strong>{:+.2f} %p²</strong></li>".format(
            escape(name), row.rolling_variance_contribution_change * 10000)
        for name, row in drivers.iterrows())
    top_names = ", ".join(escape(name) for name in top.index)
    path.write_text(f"""<!doctype html>
<html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>업종 간 수익률 격차</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f2f6f5;color:#172d32;font:16px/1.6 system-ui,sans-serif}}
main{{max-width:1050px;margin:auto;padding:36px 20px}}h1{{font-size:clamp(28px,5vw,48px);letter-spacing:-.05em;line-height:1.15;margin:6px 0 18px}}
h2{{margin:0 0 10px;letter-spacing:-.03em}}section{{background:white;border:1px solid #dce6e3;border-radius:14px;margin:16px 0;padding:22px}}
p{{margin:8px 0}}small,.muted{{color:#52656b}}svg{{width:100%;height:auto}}svg text{{font:12px system-ui;fill:#40565a}}svg line{{stroke:#dce6e3}}
table{{border-collapse:collapse;width:100%;text-align:right;font-variant-numeric:tabular-nums}}th,td{{padding:7px;border-bottom:1px solid #e0e8e6}}th:first-child,td:first-child{{text-align:left}}.scroll{{overflow:auto}}
@media print{{body{{background:white}}section,tr{{break-inside:avoid}}}}
</style>
<main><header><p class="muted">코스피·코스닥 · {dates[0]}–{dates[-1]} · 고정 비교 업종 {len(sectors)}개</p>
<h1>업종 간 수익률 차이는 벌어졌는가?</h1>
<p><strong>같은 길이의 60거래일 성과로 비교하면, 업종 간 격차는 {direction}.</strong>
 평균 업종 간 표준편차는 초반 {early*100:.2f}%p에서 후반 {late*100:.2f}%p로 변했다.</p></header>
<section><h2>최근 60거래일 수익률의 업종 간 격차</h2>
<p class="muted">업종 간 표준편차 · 단위 %p</p>{chart(table.rolling_60_std, "최근 60거래일 수익률 격차", dates)}
<p class="muted">초반 비교 구간 {early_period[0]}–{early_period[1]} · 후반 비교 구간 {late_period[0]}–{late_period[1]}.
 각 구간의 60개 관측값을 평균했으며 그래프의 이동 구간은 서로 겹친다.</p></section>
<section><h2>분석 시작 이후 누적 수익률의 업종 간 격차</h2>
<p class="muted">업종 간 표준편차 · 단위 %p. 시작점은 모든 업종의 누적 수익률이 0%로 같다.</p>
{chart(table.cumulative_std, "누적 수익률의 업종 간 격차", dates)}
<p>종료일의 누적 수익률 격차에 가장 크게 기여한 업종은 {top_names} 순이다.
 각 업종의 전체 업종 평균으로부터의 거리 제곱으로 기여도를 계산했다.</p></section>
<section><h2>최근 성과 격차 변화에 기여한 업종</h2><ul>{drivers_cells}</ul>
<p class="muted">후반과 초반의 업종별 분산 기여도 차이. 양수는 격차 확대 방향, 음수는 축소 방향이다.</p></section>
<section><h2>업종별 누적 주가 수익률</h2><div class="scroll"><table>
<thead><tr><th>업종</th><th>누적 수익률</th><th>일간 종목 수 중앙값</th><th>종료일 분산 기여 비중</th></tr></thead>
<tbody>{cells}</tbody></table></div></section>
<section><h2>분석 기준</h2>
<p>업종별 일간 수익률은 인접한 두 분석 거래일에 종가가 있는 종목을 같은 비중으로 평균했다.
 매 수익률 날짜에 유효 종목이 {MIN_STOCKS}개 이상인 업종을 고정해 시기별 격차를 비교했다.
 업종 분류는 기존 보고서의 종목별 분류를 고정해 적용했다.</p>
<p>배당을 포함하지 않은 미수정 종가를 사용했다. 인접 종가가 50% 넘게 변하거나 한쪽 거래량이 0이면서 가격이 변한 경우를 제외했다.
 이 기준으로 제외한 종목·날짜 조합은 {excluded:,}건이며, 업종 미분류인 유효 수익률은 {unmapped:,}건이다.
 기존 수집 자료에 복구 7일의 KRX 종가가 포함되어 있다.</p></section></main></html>""", encoding="utf-8")


def main():
    global INPUT
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=INPUT)
    parser.add_argument("--output", type=Path, default=HOME / "stock_analysis")
    args = parser.parse_args()
    INPUT = args.input
    args.output.mkdir(parents=True, exist_ok=True)
    dates, long, daily, coverage, excluded, unmapped = sector_panel()
    index, table, sectors, early, late, early_period, late_period = dispersion(dates, daily)
    output = Path(mkdtemp(prefix="sector_dispersion_" + datetime.now().strftime("%Y%m%d_%H%M%S_"),
                          dir=str(args.output)))
    long.to_csv(output / "sector_daily_returns.csv", index=False, encoding="utf-8-sig")
    daily.to_csv(output / "sector_daily_returns_fixed.csv", index_label="date", encoding="utf-8-sig")
    coverage.to_csv(output / "sector_coverage.csv", index_label="sector", encoding="utf-8-sig")
    index.mul(100).to_csv(output / "sector_cumulative_index.csv", index_label="date", encoding="utf-8-sig")
    table.to_csv(output / "sector_dispersion.csv", index_label="date", encoding="utf-8-sig")
    sectors.to_csv(output / "sector_contributions.csv", index_label="sector", encoding="utf-8-sig")
    report = output / "sector_return_dispersion.html"
    html_report(report, dates, table, sectors, coverage, early, late, early_period, late_period, excluded, unmapped)
    print("Sessions: {} | fixed sectors: {}".format(len(dates), daily.shape[1]))
    print("Cumulative dispersion at end: {:.2f} pp".format(table["cumulative_std"].iloc[-1] * 100))
    print("Rolling 60-session dispersion: early {:.2f} pp | late {:.2f} pp".format(early * 100, late * 100))
    print("Highest cumulative returns:")
    print(sectors["cumulative_return"].sort_values(ascending=False).head(3).mul(100).round(2).to_string())
    print("Lowest cumulative returns:")
    print(sectors["cumulative_return"].sort_values().head(3).mul(100).round(2).to_string())
    print(report)


if __name__ == "__main__":
    main()
