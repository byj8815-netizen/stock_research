"""Compare stock volatility and reported debt ratios for the same quarter."""

import argparse
from collections import Counter, defaultdict
from datetime import date, timedelta
from html import escape
from pathlib import Path
from statistics import correlation, mean, median, stdev
from tempfile import mkdtemp

from analyze_pharma20_official_events import BASE, BENCHMARK, FINANCIAL, PRICE, number, read, write


def quarter(day):
    return f"{day[:4]}-Q{(int(day[5:7]) - 1) // 3 + 1}"


def load_recovered(path):
    recovered = {}
    if path is None:
        return recovered
    for row in read(path):
        status = row["status"]
        if status not in {"server_value_found", "official_filing_verified"}:
            continue
        official = number(row["official_ratio_pct"])
        value = official if status == "official_filing_verified" else number(row["server_ratio_pct"])
        source = row.get("official_source", "") if status == "official_filing_verified" else "server_snapshot_audit"
        key = row["code"], row["period"]
        if value is None or value < 0 or not row["first_observed"] or not source or key in recovered:
            raise SystemExit(f"Invalid or duplicate recovered debt ratio: {key}")
        if official is not None and abs(official - value) > 0.01:
            raise SystemExit(f"Recovered debt ratio differs from the official reference: {key}")
        recovered[key] = (row["first_observed"], row["period"], {value}, source)
    return recovered


def get_debt_for_quarter(dates, q, financial, names, audit):
    year, qnum = q.split("-Q")
    month = 3 * int(qnum)
    target_period = f"{year}-{month:02d}"
    next_month = date(int(year) + (month == 12), month % 12 + 1, 1)
    last_check = (next_month + timedelta(days=89)).isoformat()
    # A saved value may first become available during the next calendar quarter.
    eligible = [day for day in dates if day >= next_month.isoformat() and day <= last_check]
    sample_days = sorted(set(eligible[::5] + eligible[-1:]))
    observations = {}
    for snapshot in sample_days:
        path = financial / (snapshot + ".csv.gz")
        if not path.is_file():
            audit["missing_financial_files"] += 1
            continue
        values = defaultdict(set)
        for row in read(path):
            code = row["code"].strip().upper().zfill(6)
            if (code not in names or code in observations or row["metric"] != "debt_ratio"
                    or row["scope"] != "quarterly" or row["kind"] != "unmarked"
                    or row["period_end_month"] != target_period):
                continue
            value = number(row["raw_value"])
            if value is not None:
                values[code].add(value)
        observations.update({code: (snapshot, target_period, items) for code, items in values.items()})
        if len(observations) == len(names):
            break
    return observations, bool(sample_days)


def ranks(values):
    result = [0.0] * len(values)
    ordered = sorted(enumerate(values), key=lambda item: item[1])
    start = 0
    while start < len(ordered):
        end = start + 1
        while end < len(ordered) and ordered[end][1] == ordered[start][1]:
            end += 1
        midrank = (start + 1 + end) / 2
        for index, _ in ordered[start:end]:
            result[index] = midrank
        start = end
    return result


def spearman(left, right):
    if len(left) < 4 or len(set(left)) < 2 or len(set(right)) < 2:
        return None
    return correlation(ranks(left), ranks(right))


def volatility_summary(rows):
    usable = [r for r in rows if r["status"] == "included"]
    thresholds = {q: median(r["debt_ratio_pct"] for r in usable if r["quarter"] == q)
                  for q in {r["quarter"] for r in usable}}
    for r in rows:
        r["debt_group"] = ""
        if r["status"] == "included":
            threshold = thresholds[r["quarter"]]
            value = r["debt_ratio_pct"]
            r["debt_group"] = "높음" if value > threshold else "낮음" if value < threshold else "중앙값과 같음"
    groups = defaultdict(list)
    for r in usable:
        for period in (r["quarter"], "전체"):
            groups[period, "전체"].append(r)
            groups[period, r["debt_group"]].append(r)
    summary = []
    for (period, group), members in sorted(groups.items()):
        for regime in ("all", "ordinary", "stress"):
            values = [r[regime + "_vol_pct"] for r in members]
            summary.append(dict(quarter=period, group=group, regime=regime,
                                observations=len(members), stocks=len({r["code"] for r in members}),
                                median_debt_pct=median(r["debt_ratio_pct"] for r in members),
                                median_vol_pct=median(values),
                                spearman_rho=spearman([r["debt_ratio_pct"] for r in members], values)
                                if group == "전체" else None))
    return summary


def table(headers, rows):
    def cell(v):
        if v is None or v == "":
            return "—"
        return f"{v:.3f}" if isinstance(v, float) else escape(str(v))

    return ("<div class='scroll'><table><thead><tr>"
            + "".join(f"<th scope='col'>{escape(h)}</th>" for h in headers)
            + "</tr></thead><tbody>" + "".join("<tr>" + "".join(f"<td>{cell(v)}</td>" for v in r)
                                              + "</tr>" for r in rows)
            + "</tbody></table></div>")


def render(summary, coverage, audit, threshold):
    labels = {"all": "전체", "ordinary": "보통일", "stress": "급락일"}
    totals = [[r["group"], labels[r["regime"]], r["observations"], r["stocks"],
               r["median_debt_pct"], r["median_vol_pct"], r["spearman_rho"]]
              for r in summary if r["quarter"] == "전체"]
    quarters = [[r["quarter"], r["start"], r["end"], r["sessions"], r["stress_days"],
                 r["ordinary_days"], r["included"]] for r in coverage]
    counts = [[status, n] for status, n in sorted(audit.items())]
    contrasts = []
    for regime in ("ordinary", "stress"):
        groups = {r["group"]: r["median_vol_pct"] for r in summary
                  if r["quarter"] == "전체" and r["regime"] == regime}
        high, low = groups.get("높음"), groups.get("낮음")
        contrasts.append([labels[regime], high, low,
                          high - low if high is not None and low is not None else None])
    return f"""<!doctype html>
<html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>제약 종목 · 부채비율과 주가 변동성</title>
<style>body{{margin:0;background:#f5f6fc;color:#18243e;font:16px/1.6 system-ui,sans-serif}}
main{{max-width:1030px;margin:auto;padding:24px}}section,header{{background:white;padding:24px;margin-bottom:16px;border-top:3px solid #5367c8}}
table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}th,td{{padding:.55em;text-align:left;border-bottom:1px solid #dce2ef;white-space:nowrap}}
thead{{background:#edf0ff}}.scroll{{overflow:auto}}</style><main>
<header><h1>부채비율이 높은 제약 종목이 더 크게 흔들렸나?</h1><p>저장 업종 기준 · 분기별 비교</p></header>
<section><h2>부채비율과 주가 변동성</h2>
<p>같은 결산분기의 부채비율과 그 분기의 주가 변동성을 비교했다. 분기 종료 후 최대 90일 동안 서버 저장본을 5거래일 간격으로 확인해 해당 결산분기의 추정 표시가 없는 값을 찾았다. 예를 들어 6월 말 부채비율을 8월 자료에서 찾으면, 4~6월 주가 변동성과 비교했다. 같은 분기의 비교 종목 중앙값을 기준으로 높음·낮음을 정했다. 변동성은 일간 종가 수익률의 표준편차다.</p>
{table(["부채비율 집단","시장 구간","종목·분기 수","종목 수","부채비율 중앙값 (%)",
        "일간 변동성 중앙값 (%)","스피어만 순위상관"], totals)}
</section><section><h2>급락일과 보통일</h2>
<p>41개 업종의 일간 수익률을 동일 비중으로 평균한 값이 전체 관측 기간의 하위 10%이면서 음수인 날을 급락일로 정했다. 기준 수익률은 약 {threshold:.2%}다. 보통일은 시장 수익률 절대값 상위 10%와 급락일을 제외한 날이다. 급락일 4일, 보통일 20일, 전체 30일 이상 유효 수익률이 있는 같은 종목·분기에서 두 시장 구간을 비교했다.</p>
{table(["시장 구간","높은 집단 변동성 (%)","낮은 집단 변동성 (%)","두 집단 차이 (%p)"], contrasts)}
{table(["분기","관측 시작","관측 종료","거래일","급락일","보통일","비교 종목"], quarters)}
<p>자료가 결산분기 종료 전에 끝난 경우 해당 분기의 비교값을 비워 뒀다. 순위상관과 집단별 중앙값은 같은 기간의 관계를 요약한다. 전체 표는 동일 종목의 여러 분기 관측을 포함한다.</p>
</section><section><h2>자료 점검</h2>{table(["처리 내역","건수"], counts)}
<p><a href="debt_events.csv">종목·분기별 계산과 제외 사유</a> · <a href="debt_summary.csv">분기별 변동성 요약</a></p>
</section></main></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calendar", type=Path, required=True, help="Q2 release calendar used for the 20-stock list")
    parser.add_argument("--price", type=Path, default=PRICE)
    parser.add_argument("--financial", type=Path, default=FINANCIAL)
    parser.add_argument("--benchmark", type=Path, default=BENCHMARK)
    parser.add_argument("--gap-audit", type=Path, help="Audit CSV with verified recovered server observations")
    parser.add_argument("--expected-stocks", type=int, default=20)
    args = parser.parse_args()
    calendar = list(read(args.calendar))
    names = {r["code"]: r["name"] for r in calendar}
    pre_formation = {(r["code"], quarter(r["period"])) for r in calendar if r["evidence_type"] == "설립 전"}
    recovered = load_recovered(args.gap_audit)
    if len(names) != args.expected_stocks:
        raise SystemExit(f"Expected {args.expected_stocks} stocks in the supplied calendar.")
    dates = sorted(r["date"] for r in read(args.price / "collection_quality.csv") if r["usable"].strip().lower() == "true")
    if len(set(dates)) != len(dates) or len(dates) < 30:
        raise SystemExit("Insufficient or duplicate usable trading dates.")
    market = {}
    valid_dates = set(dates)
    for row in read(args.benchmark):
        day = row.pop("date")
        values = [number(v) for v in row.values()]
        if day in valid_dates and len(values) == 41 and all(v is not None for v in values):
            market[day] = mean(values)
    if len(market) < 30:
        raise SystemExit("Insufficient dates with all 41 benchmark sectors.")
    count = max(1, len(market) // 10)
    lowest = sorted(market, key=lambda day: (market[day], day))[:count]
    stress = {day for day in lowest if market[day] < 0}
    extreme = set(sorted(market, key=lambda day: (-abs(market[day]), day))[:count])
    ordinary = market.keys() - stress - extreme
    if not stress:
        raise SystemExit("No negative benchmark return among the lowest decile.")
    threshold = max(market[d] for d in stress)

    quarter_indices = defaultdict(list)
    for i, day in enumerate(dates):
        quarter_indices[quarter(day)].append(i)
    windows = {q: indices for q, indices in quarter_indices.items() if len(indices) >= 30}
    if not windows:
        raise SystemExit("No quarter with at least 30 usable sessions.")

    close = {}
    for i, day in enumerate(dates):
        values = defaultdict(set)
        for r in read(args.price / "daily_shards" / (day + ".csv")):
            code = r["code"].strip().upper().zfill(6)
            if code in names and r["trading_date"] == day and r["status"] in {"TRADED_VALID", "ZERO_VOLUME_NO_TRADE"}:
                value = number(r["close"])
                if value is not None and value > 0:
                    values[code].add(value)
        for code, prices in values.items():
            if len(prices) == 1:
                close[code, i] = next(iter(prices))

    audit = Counter()
    rows, coverage = [], []
    for q, indices in windows.items():
        first = indices[0]
        observations, checked = get_debt_for_quarter(dates, q, args.financial, names, audit)
        year, qnum = q.split("-Q")
        target_period = f"{year}-{int(qnum) * 3:02d}"
        recovery_count = 0
        included = 0
        for code, name in names.items():
            snapshot, period, values = observations.get(code, ("", "", set()))
            debt_source = "server_snapshot" if values else ""
            key = (code, target_period)
            if not values and (code, q) not in pre_formation and key in recovered:
                snapshot, period, values, debt_source = recovered[key]
                recovery_count += 1
            debt = next(iter(values)) if len(values) == 1 else None
            returns = defaultdict(list)
            discontinuities = 0
            for i in indices:
                day = dates[i]
                prev, last = close.get((code, i - 1)), close.get((code, i))
                if prev is None or last is None or day not in market:
                    continue
                change = last / prev - 1
                if abs(change) > .5:
                    discontinuities += 1
                    continue
                returns["all"].append(change)
                if day in stress:
                    returns["stress"].append(change)
                if day in ordinary:
                    returns["ordinary"].append(change)
            status = ("before_formation" if (code, q) in pre_formation else
                      "no_post_quarter_archive" if not checked and not values else
                      "conflicting_debt_values" if len(values) > 1 else "missing_debt" if debt is None
                      else "negative_debt_ratio" if debt < 0 else "insufficient_total_returns" if len(returns["all"]) < 30
                      else "insufficient_stress_returns" if len(returns["stress"]) < 4
                      else "insufficient_ordinary_returns" if len(returns["ordinary"]) < 20 else "included")
            audit[status] += 1
            included += status == "included"
            row = dict(quarter=q, code=code, name=name, start=dates[first], end=dates[indices[-1]],
                       debt_snapshot=snapshot, debt_period=period, debt_ratio_pct=debt, debt_source=debt_source,
                       removed_price_jumps=discontinuities, status=status)
            for regime in ("all", "ordinary", "stress"):
                data = returns[regime]
                row[regime + "_days"] = len(data)
                row[regime + "_vol_pct"] = 100 * stdev(data) if status == "included" else None
            rows.append(row)
        if recovery_count:
            print(q, "debt ratios recovered:", recovery_count)
        coverage.append(dict(quarter=q, start=dates[first], end=dates[indices[-1]], sessions=len(indices),
                             stress_days=sum(dates[i] in stress for i in indices),
                             ordinary_days=sum(dates[i] in ordinary for i in indices), included=included))

    summary = volatility_summary(rows)
    out = Path(mkdtemp(prefix="pharma20_q4_debt_same_quarter_", dir=BASE))
    write(out / "debt_events.csv", list(rows[0]), rows)
    write(out / "debt_coverage.csv", list(coverage[0]), coverage)
    fields = "quarter group regime observations stocks median_debt_pct median_vol_pct spearman_rho".split()
    write(out / "debt_summary.csv", fields, summary)
    (out / "debt_presentation.html").write_text(render(summary, coverage, audit, threshold), encoding="utf-8")
    print("Stress threshold:", f"{threshold:.2%}")
    print("Audit:", dict(audit))
    print("Quarter | sessions | stress days | ordinary days | included stocks")
    for r in coverage:
        print(*(r[k] for k in ("quarter", "sessions", "stress_days", "ordinary_days", "included")), sep=" | ")
    print("Group | regime | stock-quarters | stocks | median debt % | median daily volatility % | Spearman")
    for r in summary:
        if r["quarter"] == "전체":
            print(*(r[k] for k in fields[1:]), sep=" | ")
    print(out)


if __name__ == "__main__":
    main()
