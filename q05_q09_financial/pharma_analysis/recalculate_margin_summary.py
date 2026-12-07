"""Recalculate the presentation's Q1 summary from the reviewed CSV inputs."""

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import median

from analyze_pharma20_official_events import read, write


def apply_reviews(events, windows, prior_margins):
    reviewed_windows = {
        (row["code"], row["period"]): row
        for row in windows if row["status"] == "분석 포함"
    }
    reviewed_margins = {
        (row["code"], row["current_period"]): float(row["recovered_prior_margin_pct"])
        for row in prior_margins
        if row["review_status"] == "공시로 복구" and row["recovered_prior_margin_pct"]
    }
    for event in events:
        key = event["code"], event["period"]
        window = reviewed_windows.get(key)
        if window and event["status"] == "missing_price_or_benchmark":
            if (event["return_start"], event["return_end"]) != (window["start"], window["end"]):
                raise ValueError(f"Reviewed price dates differ for {key}")
            stock, market = float(window["stock_return"]), float(window["market_return"])
            event.update(status="included", raw_return_pct=stock,
                         benchmark_return_pct=market, market_difference_pp=stock - market)
        if key in reviewed_margins and event["margin_pct"]:
            prior = reviewed_margins[key]
            event.update(prior_margin_pct=prior,
                         margin_change_pp=round(float(event["margin_pct"]) - prior, 6))

        # 샤페론의 2024년 4분기 매출은 원문 대조 결과 0원이다.
        # 해당 분기 이익률과 이를 직전 분기로 쓰는 변화폭은 정의할 수 없다.
        if key == ("378800", "2024-12"):
            event["status"] = "zero_revenue_verified"
        if key == ("378800", "2025-03"):
            event.update(prior_margin_pct="", margin_change_pp="")


def summarize(events):
    periods = defaultdict(list)
    for row in events:
        if row["status"] == "included":
            periods[row["period"]].append(row)

    groups = defaultdict(list)
    for rows in periods.values():
        midpoint = median(float(row["margin_pct"]) for row in rows)
        for row in rows:
            margin = float(row["margin_pct"])
            level = "높음" if margin > midpoint else "낮음" if margin < midpoint else "중앙값과 같음"
            change = row["margin_change_pp"]
            direction = "미확인"
            if change != "":
                change = float(change)
                direction = "상승" if change > 0 else "하락" if change < 0 else "동일"
            groups["이익률 수준", level].append(row)
            groups["직전 분기 대비", direction].append(row)

    return [
        dict(dimension=dimension, group=group, n=len(rows),
             median_return_pct=median(float(row["raw_return_pct"]) for row in rows),
             median_market_difference_pp=median(float(row["market_difference_pp"]) for row in rows))
        for (dimension, group), rows in sorted(groups.items())
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--price-review", type=Path, required=True)
    parser.add_argument("--margin-review", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    events = list(read(args.events))
    if not events:
        parser.error("The input contains no margin events.")
    apply_reviews(events, read(args.price_review), read(args.margin_review))
    summary = summarize(events)
    if not summary:
        parser.error("The input contains no included margin events.")
    args.output_dir.mkdir(parents=True, exist_ok=False)
    write(args.output_dir / "margin_events.csv", list(events[0]), events)
    write(args.output_dir / "margin_summary.csv", list(summary[0]), summary)


if __name__ == "__main__":
    main()
