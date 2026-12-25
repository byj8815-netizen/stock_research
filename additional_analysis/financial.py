"""Q5–Q9. Use verified event tables and the archived price panel."""
import re
from collections import Counter, defaultdict
from datetime import date

import numpy as np


def key(row):
    return row["code"], row["period"]


def summary(groups):
    return {k: dict(n=len(v), median=np.median(v)) for k, v in sorted(groups.items())}


def margins(src, p):
    recovered = {key(r): r for r in src.csv("pharma_sector_margin_price_recovered_windows.csv")
                 if r["status"] == "분석 포함"}
    prior = {(r["code"], r["current_period"]): float(r["recovered_prior_margin_pct"])
             for r in src.csv("pharma_sector_margin_gap_review.csv") if r["review_status"] == "공시로 복구"}
    quarters = defaultdict(list)
    for r in src.csv("margin_events.csv"):
        k = key(r)
        if k == ("378800", "2024-12"):
            continue  # invalid zero sales, also invalidates next quarter's comparison
        if r["status"] == "missing_price_or_benchmark" and k in recovered:
            w = recovered[k]
            r.update(status="included", raw_return_pct=w["stock_return"],
                     return_start=w["start"], return_end=w["end"],
                     market_difference_pp=float(w["stock_return"]) - float(w["market_return"]))
        if r["status"] != "included":
            continue
        if k in prior:
            r.update(prior_margin_pct=prior[k], margin_change_pp=float(r["margin_pct"]) - prior[k])
        r["change"] = 0 if k == ("378800", "2025-03") else float(r["margin_change_pp"] or 0)
        quarters[r["period"]].append(r)
    groups = defaultdict(list)
    excluded = Counter()
    codes = set()
    for rows in quarters.values():
        level = np.median([float(r["margin_pct"]) for r in rows])
        before = np.median([float(r["prior_margin_pct"]) for r in rows if r["change"]])
        for r in rows:
            ret = float(r["raw_return_pct"])
            x = float(r["margin_pct"])
            groups["level_" + ("high" if x > level else "low" if x < level else "tie")].append(ret)
            if not r["change"]:
                continue
            sign = "up" if r["change"] > 0 else "down"
            groups[sign].append(ret)
            groups["excess_" + sign].append(float(r["market_difference_pp"]))
            b = float(r["prior_margin_pct"])
            label = "high" if b > before else "low" if b < before else "tie"
            groups["prior_" + label + "_" + sign].append(ret)
            t = p.day[r["return_start"]]
            if p.day[r["return_end"]] != t + 20:
                raise ValueError(f"20일 구간 불일치 {key(r)}")
            if t+60 >= len(p.dates):
                excluded["short"] += 1
                continue
            # Preserve recovered 20-day returns. Only test the extra 40 days.
            path = p.close[p.index[r["code"]], t+20:t+61]
            if not np.all(path > 0):
                excluded["missing"] += 1
                continue
            if np.any(abs(path[1:]/path[:-1]-1) > .5):
                excluded["jump"] += 1
                continue
            codes.add(r["code"])
            groups["matched20_" + sign].append(ret)
            groups["matched60_" + sign].append((100 + ret) * path[-1] / path[0] - 100)
    result = summary(groups)
    for prefix in ("", "excess_", "matched20_", "matched60_"):
        result[prefix+"gap"] = result[prefix+"up"]["median"] - result[prefix+"down"]["median"]
    return {"Q5": dict(result, excluded=excluded, matched_stocks=len(codes))}


def earnings(src, p):
    calendar = {key(r): r for r in src.csv("pharma_sector_calendar.csv")
                if r["evidence_type"] == "분기 실적 공개"}
    delays = [(date.fromisoformat(r["profit_first_observed"]) -
               date.fromisoformat(calendar[key(r)]["earliest_documented_quarter_release_date"])).days
              for r in src.csv("q2_event_audit.csv") if key(r) in calendar and r["profit_first_observed"]]
    result = {"delay_days": dict(n=len(delays), minimum=min(delays), median=np.median(delays), maximum=max(delays))}
    events = []
    for r in src.csv("forecast_events.csv"):
        if r["basis"] != "direct" or r["status"] != "included":
            continue
        error = float(r["forecast_minus_actual"])
        if error == 0:
            continue
        clock = calendar[key(r)]["matched_exchange_filing_time_kst"]
        t = int(np.searchsorted(p.dates, r["release"], side="right" if clock >= "15:30" else "left"))
        a = p.close[p.index[r["code"]]]
        if t < 10 or t+10 >= len(a) or not np.all(a[t-10:t+11] > 0):
            continue
        events.append((error, t, 100 * (a[t-10:t+11]/a[t-1]-1), not clock))
    for label in ("full", "omit_gap"):
        rows = [r for r in events if label == "full" or not r[1]-10 < p.gap <= r[1]+10]
        beat, miss = [np.array([r[2] for r in rows if (r[0] < 0) == side]) for side in (True, False)]
        a, b = np.median(beat, axis=0), np.median(miss, axis=0)
        gap = (a-b)[10:]
        worst = [max(abs(gap[h:] - gap[h])) for h in range(8)]
        stable = {eps: next((h for h, v in enumerate(worst) if v <= eps), None) for eps in (.25, .5, 1.)}
        result[label] = dict(n=len(rows), counts=[len(beat), len(miss)], missing_time=sum(r[3] for r in rows),
                             beat=a.tolist(), miss=b.tolist(), gap=gap.tolist(),
                             min_max_change=min(worst), first_stable=stable)
    return {"Q6": result}


def forecasts(src, p):
    rows = [r for r in src.csv("forecast_events.csv") if r["status"] == "included"]
    result = {}
    for label in ("direct", "all"):
        errors = []
        by_name = defaultdict(list)
        for r in rows:
            if label == "direct" and r["basis"] != label:
                continue
            e = float(r["forecast"]) - float(r["actual"])
            errors.append(e)
            by_name[r["name"]].append(abs(e))
        e = np.array(errors)
        ranked = sorted(summary(by_name).items(), key=lambda item: -item[1]["median"])
        result[label] = dict(n=len(e), stocks=len(ranked), over=(e > 0).sum(), under=(e < 0).sum(),
                             equal=(e == 0).sum(), median=np.median(e), median_abs=np.median(abs(e)),
                             ranking=dict(ranked))
    return {"Q7": result}


def debt(src, p):
    html = src.read("second_presentation_pharma_financials.html")
    sections = re.findall(r'<section class="selected-stocks".*?</section>', html, re.S)
    levels = {}
    for section in sections:
        if "부채비율과 전체 거래일 변동성" not in section:
            continue
        rows = re.findall(r'<tr.*?</tr>', section, re.S)
        cells = [re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', row, re.S) for row in rows]
        if not cells or cells[0][-1:] != ["2026년 2분기"]:
            continue
        for row in cells[1:]:
            match = re.fullmatch(r'([\d.]+)% / [\d.]+%', re.sub("<[^>]*>", "", row[-1]))
            if match:
                levels[row[0]] = float(match[1])
    if len(levels) != 20:
        raise ValueError(f"발표표 부채비율 20종목 필요, 추출 {len(levels)}")
    names = sorted(levels, key=levels.get)
    ix = [np.flatnonzero(p.names == name).item() for name in names]
    result = dict(median_debt=np.median(list(levels.values())), debt=levels)
    dates = p.dates[1:]
    for pct in (5, 10, 15):
        # Rank across all 549 returns before selecting 2026 Q2.
        idx = np.argsort(p.market)[:len(dates)*pct//100]
        idx = idx[(p.market[idx] < 0) & (dates[idx] >= "2026-04-01") & (dates[idx] <= "2026-06-30")]
        r = 100 * p.r[np.ix_(ix, idx)]
        vol = np.nanstd(r, axis=1, ddof=1)
        result[pct] = dict(days=len(idx), min_valid=np.isfinite(r).sum(axis=1).min(),
                           low=np.median(vol[:10]), high=np.median(vol[10:]), volatility=dict(zip(names, vol)))
        if pct == 10:
            keep = ~np.isin(dates[idx], ["2026-04-02", "2026-06-08"])
            result["omit_two_days"] = dict(zip(names, np.nanstd(r[:, keep], axis=1, ddof=1)))
    return {"Q8": result}


def pbr(src, p):
    rows = src.csv("pharma_sector_low_pbr_results.csv")
    result = {}
    for c in (1, .8):
        low = [r for r in rows if r["low_pbr"] == "True" and float(r["start_pbr"]) < c]
        end = [float(r["end_pbr"]) for r in low if r["end_pbr"]]
        groups = defaultdict(list)
        for r in low:
            if r["screened_return_pct"]:
                groups[r["roe_group"]].append(float(r["screened_return_pct"]))
        result[c] = dict(n=len(low), valid=len(end), resolved=sum(x >= 1 for x in end), roe=summary(groups))
    return {"Q9": result}
