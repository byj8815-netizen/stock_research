"""Compare sector correlations using the existing dispersion analysis outputs."""

from argparse import ArgumentParser
from html import escape
from pathlib import Path
from tempfile import mkdtemp

import numpy as np
import pandas as pd


DEFAULT = Path.home() / "stock_analysis/sector_dispersion_20261123_153822_j5dajmli"
WINDOW = 60


def average_correlation(matrix):
    values = matrix.to_numpy()[np.triu_indices(len(matrix), k=1)]
    if not np.isfinite(values).all():
        raise ValueError("Undefined correlation: check for a sector with constant returns")
    return float(values.mean())


def analyze(returns):
    market = returns.mean(axis=1)
    cutoff = market.abs().quantile(.9)
    shock = market.abs().ge(cutoff)
    regimes = {
        "전체": pd.Series(True, index=returns.index),
        "보통": ~shock,
        "급변": shock,
        "급등": shock & market.gt(0),
        "급락": shock & market.lt(0),
    }
    matrices = {name: returns.loc[mask].corr() for name, mask in regimes.items() if mask.sum() >= 10}
    summary = pd.DataFrame([
        {"구간": name, "거래일": int(mask.sum()),
         "평균 상관": average_correlation(matrices[name]) if name in matrices else np.nan}
        for name, mask in regimes.items()
    ])
    rolling = pd.Series({
        returns.index[end - 1]: average_correlation(returns.iloc[end - WINDOW:end].corr())
        for end in range(WINDOW, len(returns) + 1)
    }, name="mean_correlation")
    return cutoff, summary, matrices, rolling


def line_chart(series, label="60거래일 이동 평균 상관"):
    values = series.to_numpy()
    low, high = min(0, values.min()), max(.1, values.max())
    xs = np.linspace(55, 739, len(values))
    ys = 200 - 170 * (values - low) / (high - low)
    points = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    ticks = "".join(
        f'<text x="{xs[i]:.1f}" y="223" text-anchor="{anchor}">{escape(str(series.index[i]))}</text>'
        for i, anchor in ((0, "start"), (len(xs)//2, "middle"), (-1, "end"))
    )
    grid = "".join(
        f'<line x1="55" x2="739" y1="{y}" y2="{y}"/><text x="45" y="{y+4}" text-anchor="end">{v:.2f}</text>'
        for y, v in zip(np.linspace(200, 30, 5), np.linspace(low, high, 5))
    )
    return (f'<svg viewBox="0 0 780 240" role="img" aria-label="{escape(label)}">'
            f'{grid}<polyline points="{points}" fill="none" stroke="#087b70" stroke-width="2"/>{ticks}</svg>')


def heatmap(matrix):
    headers = "".join(f'<th title="{escape(str(name))}">{i}</th>' for i, name in enumerate(matrix.columns, 1))
    rows = []
    for index, (name, values) in enumerate(matrix.iterrows(), 1):
        cells = []
        for other, value in values.items():
            color = "0,109,99" if value >= 0 else "179,69,42"
            label = escape(f"{name} × {other}: {value:+.3f}")
            cells.append(f'<td title="{label}" style="background:rgba({color},{abs(value)*.72:.2f})">{value:.2f}</td>')
        rows.append(f'<tr><th>{index} {escape(str(name))}</th>{"".join(cells)}</tr>')
    return f'<div class="scroll"><table class="heat"><thead><tr><th>업종</th>{headers}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'


def dispersion_section(folder):
    dispersion = pd.read_csv(folder / "sector_dispersion.csv", index_col="date")
    sectors = pd.read_csv(folder / "sector_contributions.csv").set_index("sector")
    rolling = dispersion["rolling_60_std"].dropna()
    early, late = rolling.head(WINDOW).mean(), rolling.tail(WINDOW).mean()
    direction = "확대" if late > early else "축소" if late < early else "유지"
    ranked = sectors.cumulative_return.sort_values()
    drivers = sectors.rolling_variance_contribution_change
    variance_increased = drivers.sum() >= 0
    drivers = drivers[drivers.gt(0) if variance_increased else drivers.lt(0)].sort_values(
        ascending=not variance_increased)
    names = ", ".join(f"{escape(str(name))} ({value*10000:+.2f} %p²)" for name, value in drivers.head(5).items())
    rows = "".join(f"<tr><th>{escape(str(name))}</th><td>{value:+.2%}</td></tr>"
                   for name, value in ranked.iloc[::-1].items())
    chart = line_chart(dispersion.cumulative_variance * 10000, "누적 수익률 업종 간 분산 추이")
    return (f'<section><h2>업종 간 수익률 격차</h2><p>최근 60거래일 수익률의 업종 간 표준편차가 '
            f'초반 {early*100:.2f}%p에서 후반 {late*100:.2f}%p로 {direction}됐다. '
            f'종료일 누적 수익률의 업종 간 표준편차는 {dispersion.cumulative_std.iloc[-1]*100:.2f}%p였다.</p>'
            f'<p>누적 수익률은 {escape(str(ranked.index[-1]))} {ranked.iloc[-1]:+.2%}가 가장 높고, '
            f'{escape(str(ranked.index[0]))} {ranked.iloc[0]:+.2%}가 가장 낮았다.</p>'
            f'<p>이동 분산 변화에 같은 방향으로 기여한 상위 업종은 {names or "없음"}이다.</p>'
            f'<h3>누적 수익률의 업종 간 분산 추이 (%p²)</h3>{chart}'
            f'<details><summary>업종별 누적 수익률 전체 보기</summary><table>{rows}</table></details></section>')


def report(path, folder, returns, summary, matrices, rolling, cutoff):
    groups = summary.set_index("구간")
    normal, shock = groups.loc[["보통", "급변"], "평균 상관"]
    early, late = rolling.head(WINDOW).mean(), rolling.tail(WINDOW).mean()
    rows = "".join(f"<tr><th>{name}</th><td>{int(row['거래일'])}</td>"
                   f"<td>{row['평균 상관']:.3f}</td></tr>" if pd.notna(row["평균 상관"])
                   else f"<tr><th>{name}</th><td>{int(row['거래일'])}</td><td>표본 부족</td></tr>"
                   for name, row in groups.iterrows())
    path.write_text(f"""<!doctype html><html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>업종별 성과와 동조화</title>
<style>
body{{background:#edf4f2;color:#173134;font:16px/1.6 system-ui,sans-serif;margin:0}}main{{max-width:1100px;margin:auto;padding:2rem 1rem}}section{{background:white;padding:1.2rem;border-radius:12px;margin:1rem 0}}
h1,h2{{line-height:1.25}}h2{{margin-top:0}}.scroll{{overflow:auto}}table{{border-collapse:collapse;font-variant-numeric:tabular-nums}}td,th{{padding:.3rem .55rem;border-bottom:1px solid #dfe9e6;text-align:right}}th:first-child{{text-align:left}}
.heat td,.heat th{{font-size:.75rem;white-space:nowrap}}svg{{width:100%;height:auto}}svg text{{font:12px system-ui;fill:#45615c}}svg line{{stroke:#dbe7e2}}a{{color:#086d63}}
</style><main><h1>업종별 성과 격차와 동조화</h1>
<p>수익률 산출일 {returns.index[0]}~{returns.index[-1]} · {len(returns)}일 · 고정 업종 {returns.shape[1]}개</p>
{dispersion_section(folder)}
<section><h2>시장 급변일과 보통 날의 동조화</h2>
<p>평균 상관은 보통 날 {normal:.3f}, 급변일 {shock:.3f}였다. 급변일에서 보통 날을 뺀 차이는 {shock-normal:+.3f}다.</p>
<table><thead><tr><th>구간</th><th>수익률 산출일</th><th>평균 상관</th></tr></thead><tbody>{rows}</tbody></table>
<p>시장 대용 지표는 41개 업종의 동일비중 일간 수익률이다. 절대수익률 상위 10%를 급변일로 분류했다.
 기준 절대수익률은 {cutoff:.2%}다. 급등·급락 구분도 함께 표시했다. 급변일 분류에 같은 업종 수익률이 쓰이며,
 급변일을 고르는 방식 자체가 상관 차이에 영향을 줄 수 있으므로 이 비교는 기술적 결과다.</p></section>
<section><h2>상관의 시간 변화</h2><p>최근 60거래일 기준 업종 쌍 평균 상관.
 초반 60개 관측값 평균 {early:.3f}, 후반 60개 관측값 평균 {late:.3f}.</p>{line_chart(rolling)}</section>
<section><h2>전체 기간 업종 간 일별 수익률 상관</h2>
<p>피어슨 상관계수. 평균은 자기 자신과의 상관을 빼고 서로 다른 업종 쌍을 한 번씩 사용했다.</p>{heatmap(matrices["전체"])}</section>
</main></html>""", encoding="utf-8")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT)
    folder = parser.parse_args().input
    returns = pd.read_csv(folder / "sector_daily_returns_fixed.csv", index_col="date")
    if (returns.shape != (549, 41) or not returns.index.is_unique or not returns.index.is_monotonic_increasing
            or not np.isfinite(returns.to_numpy()).all()):
        raise ValueError("Expected the verified 549 daily returns for 41 fixed sectors")
    cutoff, summary, matrices, rolling = analyze(returns)
    out = Path(mkdtemp(prefix="sector_comovement_", dir=str(folder)))
    for name, matrix in matrices.items():
        matrix.to_csv(out / f"correlation_{name}.csv", encoding="utf-8-sig", index_label="sector")
    summary.to_csv(out / "regime_summary.csv", encoding="utf-8-sig", index=False)
    rolling.to_csv(out / "rolling_correlation.csv", encoding="utf-8-sig", index_label="date")
    html = out / "sector_gap_and_comovement.html"
    report(html, folder, returns, summary, matrices, rolling, cutoff)
    print(summary.to_string(index=False))
    print(f"Rolling 60-day: early {rolling.head(WINDOW).mean():.3f} | late {rolling.tail(WINDOW).mean():.3f}")
    print(html)


if __name__ == "__main__":
    main()
