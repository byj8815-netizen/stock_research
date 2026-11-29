#!/usr/bin/env python3
"""Sample archived quote pages and export financial table evidence."""

import csv
from collections import Counter, defaultdict
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path
import re
from tempfile import mkdtemp


ROOT = Path("/mnt/data/stock")
START, END = "2024-03-27", "2026-09-02"
STOCKS = {
    "005930": "삼성전자", "000660": "SK하이닉스", "005380": "현대차",
    "105560": "KB금융", "035420": "NAVER", "034020": "두산에너빌리티",
    "068270": "셀트리온", "010120": "LS ELECTRIC",
}
METRICS = {
    "revenue": "매출액", "operating_profit": "영업이익", "operating_margin": "영업이익률",
    "debt_ratio": "부채비율", "roe": "ROE", "pbr": "PBR",
}
PERIOD = re.compile(r"(20\d{2})\s*[./-]\s*(0[1-9]|1[0-2])")
ESTIMATE = re.compile(r"\(\s*E\s*\)|\bEST(?:IMATE)?\b|추정", re.I)
NUMBER = re.compile(r"[+-]?(?:\d[\d,]*)(?:\.\d+)?%?")


class Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.tables = []

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.stack.append({"rows": [], "row": None, "cell": None, "span": 1})
        if not self.stack:
            return
        table = self.stack[-1]
        if tag == "tr":
            table["row"] = []
        elif tag in {"th", "td"} and table["row"] is not None:
            table["cell"] = []
            try:
                table["span"] = max(1, min(50, int(dict(attrs).get("colspan", 1))))
            except (ValueError, TypeError):
                table["span"] = 1

    def handle_endtag(self, tag):
        if not self.stack:
            return
        table = self.stack[-1]
        if tag in {"th", "td"} and table["cell"] is not None:
            text = " ".join(" ".join(table["cell"]).split())
            table["row"].extend([text] * table["span"])
            table["cell"] = None
        elif tag == "tr" and table["row"] is not None:
            table["rows"].append(table["row"])
            table["row"] = None
            table["cell"] = None
        elif tag == "table":
            self.tables.append(self.stack.pop()["rows"])

    def handle_data(self, text):
        if self.stack and self.stack[-1]["cell"] is not None:
            self.stack[-1]["cell"].append(text)


def sample_dates(root):
    months = defaultdict(list)
    for path in sorted(root.iterdir()):
        name = path.name
        if START <= name <= END and path.is_dir():
            try:
                day = date.fromisoformat(name)
            except ValueError:
                continue
            months[day.strftime("%Y-%m")].append(name)
    return [day for dates in months.values()
            for day in dict.fromkeys((dates[len(dates) // 2], dates[-1]))]


def read_html(path):
    data = path.read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp949")


def inspect(html):
    parser = Tables()
    parser.feed(html)
    parser.close()
    for table_no, table in enumerate(parser.tables, 1):
        headers = {}
        groups = []
        for row_no, row in enumerate(table, 1):
            compact = [re.sub(r"\s+", "", cell) for cell in row]
            if any("연간실적" in cell or "분기실적" in cell for cell in compact):
                groups = ["annual" if "연간실적" in cell else
                          "quarterly" if "분기실적" in cell else "" for cell in compact]
            if sum(bool(PERIOD.search(cell)) for cell in row) >= 2:
                headers[len(row)] = row
                continue
            if not row:
                continue
            label = re.sub(r"\s+", "", row[0]).upper()
            metric = next((key for key, value in METRICS.items()
                           if label == value or label.startswith(value + "(")), "")
            if not metric:
                continue
            header = headers.get(len(row))
            if header is None and len(row) - 1 in headers:
                header = [""] + headers[len(row) - 1]
            values = []
            if header:
                for column, (heading, cell) in enumerate(zip(header[1:], row[1:]), 1):
                    period = PERIOD.search(heading)
                    value = re.sub(r"\s+", "", cell).replace("−", "-")
                    if period and NUMBER.fullmatch(value):
                        scope = groups[column] if len(groups) == len(row) else ""
                        values.append(("-".join(period.groups()),
                                       "estimate" if ESTIMATE.search(heading) else "unmarked",
                                       value, heading, scope))
            yield table_no, row_no, metric, row, header, values


def save(path, fields, rows):
    with path.open("x", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(fields)
        writer.writerows(rows)


def main():
    dates = sample_dates(ROOT)
    if not dates:
        raise SystemExit("No sampled date folders found under " + str(ROOT))
    records, extracted, problems = [], [], []
    histories = defaultdict(lambda: defaultdict(set))
    metric_pages = Counter()
    readable = 0
    for day in dates:
        for code, name in STOCKS.items():
            path = ROOT / day / (code + ".html")
            try:
                html = read_html(path)
            except (OSError, UnicodeError) as error:
                problems.append((day, code, path, str(error)))
                continue
            readable += 1
            found = set()
            for table, row_no, metric, row, header, values in inspect(html):
                found.add(metric)
                records.append((day, code, name, table, row_no, metric,
                                " | ".join(header or []), " | ".join(row), path))
                for period, kind, value, heading, scope in values:
                    extracted.append((day, code, name, table, metric, period, kind, value, heading, scope, path))
                    if metric == "operating_profit" and kind == "estimate" and scope:
                        histories[(code, period, scope)][day].add(value.replace(",", ""))
            metric_pages.update(found)
    repeated, changed = [], 0
    for (code, period, scope), history in sorted(histories.items()):
        if len(history) < 2:
            continue
        ordered = sorted(history)
        conflict = any(len(values) > 1 for values in history.values())
        distinct = set().union(*history.values())
        changed += len(distinct) > 1 and not conflict
        repeated.append((code, STOCKS[code], period, scope, len(history), len(distinct),
                         ordered[0], " | ".join(sorted(history[ordered[0]])),
                         ordered[-1], " | ".join(sorted(history[ordered[-1]])), int(conflict)))
    base = Path.home() / "stock_analysis"
    base.mkdir(exist_ok=True)
    output = Path(mkdtemp(prefix="financial_html_audit_" + datetime.now().strftime("%Y%m%d_%H%M%S_"), dir=str(base)))
    save(output / "financial_table_rows.csv",
         ["snapshot_date", "code", "name", "table", "row", "metric", "header_cells", "row_cells", "source"], records)
    save(output / "financial_values_candidates.csv",
         ["snapshot_date", "code", "name", "table", "metric", "period_end_month", "kind", "raw_value",
          "header", "scope", "source"], extracted)
    save(output / "repeated_operating_profit_estimates.csv",
         ["code", "name", "period_end_month", "scope", "snapshots", "distinct_values", "first_snapshot",
          "first_value", "last_snapshot", "last_value", "conflicting_values_same_day"], repeated)
    save(output / "unreadable_or_missing.csv", ["snapshot_date", "code", "source", "error"], problems)
    summary = {"sampled_dates": len(dates), "sampled_stocks": len(STOCKS), "readable_pages": readable,
               "missing_or_unreadable": len(problems),
               **{key + "_pages": metric_pages[key] for key in METRICS},
               "aligned_value_cells": len(extracted),
               "operating_profit_estimate_cells": sum(r[4] == "operating_profit" and r[6] == "estimate" for r in extracted),
               "repeated_estimate_series": len(repeated), "changed_without_same_day_conflict": changed}
    save(output / "summary.csv", ["metric", "count"], summary.items())
    for key, count in summary.items():
        print(f"{key}: {count:,}")
    print(output)


if __name__ == "__main__":
    main()
