"""Analyze operating-profit forecasts for the 20 selected pharma stocks."""

import argparse
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from datetime import date, timedelta
from html import escape
from pathlib import Path
from statistics import median, quantiles
from tempfile import mkdtemp

from analyze_pharma20_official_events import BASE, FINANCIAL, number, read, write


LEADS = (90, 60, 30, 1)
COHORTS = {"직접 발표": {"direct"}, "직접 발표와 정기보고서": {"direct", "periodic"}}


def collect(calendar, financial):
    days = sorted({date.fromisoformat(row["date"]) for row in read(financial.parent / "coverage.csv")})
    events = {}
    jobs = defaultdict(list)
    for row in read(calendar):
        day = row["earliest_documented_quarter_release_date"]
        if not day:
            continue
        key = row["code"], row["period"]
        if key in events:
            raise ValueError(f"Duplicate stock and quarter: {key}")
        anchor = date.fromisoformat(day)
        basis = "periodic" if row["evidence_type"] == "정기보고서" else "direct"
        events[key] = dict(code=key[0], name=row["name"], period=key[1], basis=basis, release=day)
        for lead in LEADS:
            target = anchor - timedelta(days=lead)
            for snapshot in days[bisect_left(days, target - timedelta(days=14)):bisect_right(days, target)]:
                jobs[snapshot].append((key, lead, "estimate"))
        for snapshot in days[bisect_left(days, anchor):bisect_right(days, anchor + timedelta(days=60))]:
            jobs[snapshot].append((key, 0, "unmarked"))

    observations = {}
    missing = 0
    scanned = 0
    for snapshot, requests in sorted(jobs.items()):
        active = defaultdict(list)
        for key, lead, kind in requests:
            if lead or (key, lead) not in observations:
                active[key, kind].append(lead)
        if not active:
            continue
        path = financial / f"{snapshot}.csv.gz"
        if not path.is_file():
            missing += 1
            continue
        values = defaultdict(set)
        for row in read(path):
            if row["scope"] != "quarterly" or row["metric"] != "operating_profit":
                continue
            key = row["code"].strip().upper().zfill(6), row["period_end_month"]
            leads = active.get((key, row["kind"]))
            value = number(row["raw_value"]) if leads else None
            if value is not None:
                for lead in leads:
                    values[key, lead].add(value)
        for item, matches in values.items():
            observations[item] = snapshot.isoformat(), matches
        scanned += 1
        if scanned % 50 == 0:
            print(f"Scanned {scanned} relevant snapshot files", flush=True)
    return events, observations, scanned, missing


def observed(observations, key, lead):
    day, values = observations.get((key, lead), ("", set()))
    value = next(iter(values)) if len(values) == 1 else None
    return day, value, len(values) > 1


def build_rows(events, observations):
    scores, revisions = [], []
    for key, event in events.items():
        actual_day, actual, actual_conflict = observed(observations, key, 0)
        forecast_day, forecast, estimate_conflict = observed(observations, key, 1)
        status = ("conflicting_actual" if actual_conflict else
                  "conflicting_estimate" if estimate_conflict else
                  "missing_actual" if actual is None else
                  "missing_pre_release_estimate" if forecast is None else "included")
        error = forecast - actual if status == "included" else None
        direction = "" if error is None else "과대" if error > 0 else "과소" if error < 0 else "일치"
        scores.append(dict(**event, actual_day=actual_day, actual=actual, forecast_day=forecast_day,
                           forecast=forecast, forecast_minus_actual=error, direction=direction, status=status))
        for lead in LEADS:
            day, value, conflict = observed(observations, key, lead)
            revisions.append(dict(**event, lead_days=lead, snapshot=day, forecast=value,
                                  status="conflicting" if conflict else "missing" if value is None else "observed"))
    return scores, revisions


def summarize(scores, revisions):
    distribution, changes = [], []
    for cohort, bases in COHORTS.items():
        companies = defaultdict(list)
        for row in scores:
            if row["basis"] not in bases:
                continue
            for name in (row["name"], "전체"):
                companies[name].append(row)
        for name, rows in sorted(companies.items()):
            errors = [r["forecast_minus_actual"] for r in rows if r["status"] == "included"]
            count = len(errors)
            q1, _, q3 = quantiles(errors, n=4, method="inclusive") if count >= 2 else (None, None, None)
            counts = Counter(r["direction"] for r in rows)
            distribution.append(dict(cohort=cohort, name=name, candidates=len(rows), matched=count,
                                     error_q1=q1, error_median=median(errors) if count else None,
                                     error_q3=q3,
                                     median_abs_error=median(map(abs, errors)) if count else None,
                                     over=counts["과대"], under=counts["과소"], equal=counts["일치"],
                                     over_pct=100 * counts["과대"] / count if count else None,
                                     under_pct=100 * counts["과소"] / count if count else None))

        company_quarters = defaultdict(dict)
        for row in revisions:
            if row["basis"] in bases and row["status"] == "observed":
                company_quarters[row["code"], row["period"]][row["lead_days"]] = row
        for earlier, later in zip(LEADS, LEADS[1:]):
            company_diffs = defaultdict(list)
            for series in company_quarters.values():
                if earlier not in series or later not in series:
                    continue
                a, b = series[earlier], series[later]
                if a["snapshot"] >= b["snapshot"]:
                    continue
                delta = b["forecast"] - a["forecast"]
                for name in (a["name"], "전체"):
                    company_diffs[name].append(delta)
            for name, values in sorted(company_diffs.items()):
                changes.append(dict(cohort=cohort, name=name, earlier_days=earlier, later_days=later,
                                    pairs=len(values), median_change=median(values),
                                    raised=sum(v > 0 for v in values), cut=sum(v < 0 for v in values),
                                    unchanged=values.count(0)))
    return distribution, changes


def table(head, rows):
    def cell(value):
        if value is None or value == "":
            return "—"
        if isinstance(value, float):
            return f"{value:+,.2f}"
        return escape(str(value))

    return ("<div class='scroll'><table><thead><tr>"
            + "".join(f"<th scope='col'>{escape(label)}</th>" for label in head)
            + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(f"<td>{cell(v)}</td>" for v in row) + "</tr>" for row in rows)
            + "</tbody></table></div>")


def render(distribution, changes, revisions, scores, scanned, missing):
    direct = [r for r in distribution if r["cohort"] == "직접 발표"]
    overall = next(r for r in direct if r["name"] == "전체")
    ranked = sorted((r for r in direct if r["name"] != "전체"),
                    key=lambda r: (r["matched"] < 3, -(r["median_abs_error"] or 0), r["name"]))
    error_rows = [[r[k] for k in ("name", "matched", "candidates", "error_q1", "error_median",
                                 "error_q3", "median_abs_error")] for r in ranked]
    revision_rows = [[r[k] for k in ("name", "earlier_days", "later_days", "pairs", "median_change",
                                    "raised", "cut", "unchanged")]
                     for r in changes if r["cohort"] == "직접 발표"]
    paths = defaultdict(list)
    for r in revisions:
        if r["basis"] == "direct" and r["status"] == "observed":
            paths[r["name"], r["period"]].append(r)
    snapshot_rows = [[name, period, r["lead_days"], r["snapshot"], r["forecast"]]
                     for (name, period), rows in sorted(paths.items()) if len(rows) >= 2 for r in rows]
    direction_rows = [[r[k] for k in ("name", "matched", "over", "under", "equal", "over_pct", "under_pct")]
                      for r in [overall, *ranked]]
    comparison = [[r[k] for k in ("cohort", "matched", "candidates", "error_median",
                                    "median_abs_error", "over", "under", "equal")]
                  for r in distribution if r["name"] == "전체"]
    exclusions = Counter(r["status"] for r in scores if r["basis"] == "direct")
    return f"""<!doctype html>
<html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>제약 종목 · 영업이익 추정치</title>
<style>
body{{margin:0;background:#f5f6fc;color:#18243e;font:16px/1.6 system-ui,sans-serif}}
main{{max-width:1080px;margin:auto;padding:24px}}section,header{{background:white;padding:24px;margin-bottom:18px;border-top:3px solid #5367c8}}
h1,h2{{line-height:1.25}}.scroll{{overflow:auto}}table{{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}}
th,td{{text-align:left;padding:.45em .55em;border-bottom:1px solid #dce2ef;white-space:nowrap}}thead{{background:#edf0ff}}
details{{margin-top:1rem}}a{{color:#354da7}}</style>
<main><header><h1>영업이익 추정치는 어느 종목에서 얼마나 빗나갔나?</h1>
<p>제약 종목 · 2024년 1분기~2026년 2분기 · 직접 발표 {overall['candidates']}건 중 오차 비교 {overall['matched']}건</p></header>
<section><h2>종목별 추정 오차 분포</h2>
<p>발표 전 최대 15일 안에 저장된 마지막 추정치에서 공개 뒤 서버 재무표에서 처음 확인한 같은 분기의 실적을 뺐다. 양수면 과대 추정, 음수면 과소 추정이다. 수치는 서버 재무표 단위이며 기업 규모에 따라 같은 금액 오차의 의미가 달라질 수 있다. 비교 가능 사례가 3건 미만인 종목은 표 하단에 배치했다.</p>
{table(['종목','비교','대상','하위 25%','중앙값','상위 25%','절대오차 중앙값'], error_rows)}</section>
<section><h2>같은 분기의 추정치는 발표 전 몇 달 동안 어떻게 바뀌었나?</h2>
<p>공개 90·60·30·1일 전 각각의 기준일과 그 이전 14일 안에서 마지막으로 저장된 값을 썼다. 같은 종목과 분기의 두 시점 값이 모두 있고 실제 관측일이 다를 때 변화를 비교했다. 마지막 구간은 30일 전부터 발표 전 마지막 추정치까지다.</p>
{table(['종목','이전 기준일','이후 기준일','짝 수','수정폭 중앙값','상향','하향','유지'], revision_rows)}
<details><summary>종목·분기별 추정치와 실제 관측 날짜</summary>
{table(['종목','분기','발표 며칠 전 기준','관측 날짜','추정 영업이익'], snapshot_rows)}
</details></section>
<section><h2>빗나간 방향이 한쪽으로 쏠렸나?</h2>
<p>추정치가 실적보다 높으면 과대, 낮으면 과소로 셌다. 비율의 분모는 추정치와 실적을 대조할 수 있는 사건 수다.</p>
{table(['종목','비교 건수','과대','과소','일치','과대 비율 (%)','과소 비율 (%)'], direction_rows)}</section>
<section><h2>정기보고서 공개일을 포함한 비교</h2>
{table(['공개일 기준','비교','대상','오차 중앙값','절대오차 중앙값','과대','과소','일치'], comparison)}
<p>정기보고서 표본은 더 이른 공개 가능성이 남아 있다. 연간 공시를 통해 4분기 값을 계산한 사례는 발표일이 확인된 표본에서 제외했다.</p>
<p>직접 발표 자료 점검 · 실적 미확인 {exclusions['missing_actual']}건 · 발표 전 추정치 미확인 {exclusions['missing_pre_release_estimate']}건 · 같은 날짜에 값 충돌 {exclusions['conflicting_actual'] + exclusions['conflicting_estimate']}건. 관련 재무 파일 {scanned}개를 읽었고, 요청한 날짜 중 파일이 없는 날은 {missing}개였다.</p>
<p><a href="forecast_events.csv">종목·분기별 오차와 제외 사유</a> · <a href="forecast_snapshots.csv">발표 전 추정치 관측 자료</a></p></section>
</main></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calendar", type=Path, required=True)
    parser.add_argument("--financial", type=Path, default=FINANCIAL)
    args = parser.parse_args()
    events, observations, scanned, missing = collect(args.calendar, args.financial)
    if not any(r["basis"] == "direct" for r in events.values()):
        raise SystemExit("No documented direct earnings releases in the calendar.")
    scores, revisions = build_rows(events, observations)
    distribution, changes = summarize(scores, revisions)
    out = Path(mkdtemp(prefix="pharma20_q3_forecasts_", dir=BASE))
    write(out / "forecast_events.csv", list(scores[0]), scores)
    write(out / "forecast_snapshots.csv", list(revisions[0]), revisions)
    write(out / "forecast_distribution.csv", list(distribution[0]), distribution)
    fields = "cohort name earlier_days later_days pairs median_change raised cut unchanged".split()
    write(out / "forecast_revisions.csv", fields, changes)
    (out / "forecast_presentation.html").write_text(
        render(distribution, changes, revisions, scores, scanned, missing), encoding="utf-8")
    for r in distribution:
        if r["name"] == "전체":
            print(r)
    for r in changes:
        if r["name"] == "전체" and r["cohort"] == "직접 발표":
            print(r)
    print(out)


if __name__ == "__main__":
    main()
