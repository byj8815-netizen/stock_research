import csv
import gzip
import re
from pathlib import Path
from tempfile import mkdtemp

import pandas as pd

base = Path.home() / "stock_analysis"
research = base / "sector_dispersion_20261123_153822_j5dajmli"
history = base / "financial_history_full_v1"
returns = pd.read_csv(research / "sector_daily_returns_fixed.csv", index_col="date").sort_index()
if returns.shape[1] != 41 or returns.index.has_duplicates:
    raise SystemExit("Expected the original 41-sector return panel.")

mapping = pd.read_csv(Path.home() / "volume_report_sectors.csv",
                      dtype={"code": str}, encoding="utf-8-sig")
mapping["code"] = mapping["code"].str.strip().str.upper().str.zfill(6)
sectors = mapping.set_index("code")["sector"]
if sectors.index.has_duplicates:
    raise SystemExit("Duplicate codes in saved sector mapping.")

with (history / "coverage.csv").open(encoding="utf-8-sig", newline="") as stream:
    dates = sorted(row["date"] for row in csv.DictReader(stream))
if len(dates) != 550 or len(set(dates)) != 550:
    raise SystemExit("Expected 550 snapshot dates.")
paths = [history / "daily_financial" / f"{date}.csv.gz" for date in dates]
if not all(path.is_file() for path in paths):
    raise SystemExit("Missing snapshot files.")
out = Path(mkdtemp(prefix="sector_financial_original_", dir=base))
cutoff = "2024-07-01"
related = ["제약", "생물공학"]
baseline = {}
quarterly = out / "quarterly_operating_profit.csv.gz"
with gzip.open(quarterly.with_suffix(".tmp"), "wt", encoding="utf-8", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(["snapshot_date", "code", "sector", "period", "kind",
                     "raw_value", "header", "table"])
    for date, path in zip(dates, paths):
        with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as stock:
            reader = csv.DictReader(stock)
            for row in reader:
                metric = row["metric"]
                scope = row["scope"]
                if not (metric == "operating_profit" and scope == "quarterly"
                        or date < cutoff and scope == "annual"
                        and metric in {"operating_margin", "debt_ratio"}):
                    continue
                code = row["code"].strip().upper().zfill(6)
                sector = sectors.get(code)
                if not isinstance(sector, str):
                    continue
                period = row["period_end_month"]
                if scope == "quarterly":
                    writer.writerow([date, code, sector, period, row["kind"],
                                     row["raw_value"], row["header"], row["table"]])
                elif (sector in returns.columns and period in {"2022-12", "2023-12"}
                      and row["kind"] == "unmarked"):
                    value = row["raw_value"].replace(",", "").rstrip("%")
                    if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", value):
                        continue
                    key = (code, metric, period)
                    previous = baseline.get(key)
                    if previous is None or previous[0] != date:
                        baseline[key] = (date, {float(value)})
                    else:
                        previous[1].add(float(value))
quarterly.with_suffix(".tmp").rename(quarterly)
records = [(code, sectors[code], metric, year, date, next(iter(values)))
           for (code, metric, year), (date, values) in baseline.items()
           if len(values) == 1]
if not records:
    raise SystemExit("No unambiguous annual records before the cutoff.")
financial = pd.DataFrame(records, columns=["code", "sector", "metric", "period", "snapshot_date", "value"])
financial.to_csv(out / "baseline_financial_observations.csv", index=False, encoding="utf-8-sig")
wide = financial.pivot(index=["sector", "code"], columns=["metric", "period"], values="value")
margin22 = wide.reindex(columns=[("operating_margin", "2022-12")]).iloc[:, 0]
margin23 = wide[("operating_margin", "2023-12")]
delta = margin23 - margin22
debt = wide[("debt_ratio", "2023-12")]
aggregate = pd.DataFrame({"margin23": margin23, "margin_change_pp": delta, "debt23": debt})
sector = aggregate.groupby(level="sector").median()
sector = sector.join(aggregate.groupby(level="sector").count().add_suffix("_n"))
daily = returns.loc[returns.index >= cutoff]
market = daily.mean(axis=1)
shock = market.abs().ge(market.abs().quantile(.9))
normal, down = ~shock, shock & market.lt(0)
sector["cumulative_return_pct"] = ((1 + daily).prod(min_count=1) - 1) * 100
sector["ordinary_vol_pct"] = daily.loc[normal].std() * 100
sector["down_vol_pct"] = daily.loc[down].std() * 100
sector.to_csv(out / "sector_financial_summary.csv", encoding="utf-8-sig")
related_summary = sector.reindex(related)
related_summary.to_csv(out / "pharma_biotech_comparison.csv", encoding="utf-8-sig")
comparisons = [
    ("margin23", "cumulative_return_pct"),
    ("margin_change_pp", "cumulative_return_pct"),
    ("debt23", "ordinary_vol_pct"),
    ("debt23", "down_vol_pct"),
]
results = []
for x, y in comparisons:
    pair = sector.loc[sector[x + "_n"].ge(5), [x, y]].dropna()
    results.append((x, y, len(pair), pair[x].rank().corr(pair[y].rank())))
summary = pd.DataFrame(results, columns=["financial_metric", "price_metric", "sectors", "spearman"])
summary.to_csv(out / "sector_correlations.csv", index=False, encoding="utf-8-sig")
print(f"{len(daily)} return dates, {normal.sum()} ordinary and {down.sum()} sharp down days")
print(summary.to_string(index=False))
print(related_summary.to_string())
print("Forecast export preserves dated rows; identify first public disclosures before scoring errors.")
print(out)