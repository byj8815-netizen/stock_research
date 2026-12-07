"""Read server snapshots for missing same-quarter debt ratios without filling the panel."""

import argparse
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from tempfile import mkdtemp

from analyze_pharma20_official_events import FINANCIAL, number, read, write


def audit(events, financial, reference):
    names = {}
    ends = {}
    for row in events:
        if row["status"] not in {"missing_debt", "no_post_quarter_archive", "conflicting_debt_values"}:
            continue
        year, q = row["quarter"].split("-Q")
        month = int(q) * 3
        key = row["code"], f"{year}-{month:02d}"
        names[key] = row
        ends[key] = date(int(year) + (month == 12), month % 12 + 1, 1).isoformat()

    candidates = defaultdict(dict)
    conflicts = defaultdict(set)
    searched = Counter()
    for path in sorted(financial.glob("????-??-??.csv.gz")):
        day = path.name[:10]
        eligible = {key for key, start in ends.items() if day >= start}
        if not eligible:
            continue
        vals = defaultdict(set)
        for r in read(path):
            if r["scope"] != "quarterly" or r["metric"] != "debt_ratio" or r["kind"] != "unmarked":
                continue
            key = r["code"].strip().upper().zfill(6), r["period_end_month"]
            if key in eligible and (value := number(r["raw_value"])) is not None:
                vals[key].add(value)
        for key in eligible:
            searched[key] += 1
        for key, values in vals.items():
            if len(values) == 1:
                value = next(iter(values))
                candidates[key].setdefault(value, day)
            else:
                conflicts[key].add(day)

    results = []
    for key, row in names.items():
        observed = candidates[key]
        has_conflict = len(observed) > 1 or bool(conflicts[key])
        official = reference.get(key, {})
        recorded, recorded_date = next(iter(observed.items())) if len(observed) == 1 else (None, "")
        status = ("review_server_conflict" if has_conflict else
                  "server_value_found" if recorded is not None and recorded >= 0 else
                  "negative_server_ratio_review" if recorded is not None else
                  "official_reference_found" if official.get("debt_ratio_pct") else
                  "no_post_quarter_snapshot" if not searched[key] else "needs_official_filing")
        results.append(dict(code=key[0], name=row["name"], period=key[1], previous_status=row["status"],
                            status=status, snapshots_checked=searched[key], server_ratio_pct=recorded,
                            first_observed=recorded_date,
                            conflicting_days=" | ".join(sorted(conflicts[key])),
                            server_values=" | ".join(str(v) for v in sorted(observed)),
                            official_ratio_pct=official.get("debt_ratio_pct", ""),
                            accounting_scope=official.get("scope", ""),
                            official_source=official.get("source", "")))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--financial", type=Path, default=FINANCIAL)
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    if not args.financial.is_dir():
        raise SystemExit(f"Financial snapshots not found: {args.financial}")
    reference = {(r["code"], r["period"]): r for r in read(args.reference)} if args.reference else {}
    results = audit(list(read(args.run / "debt_events.csv")), args.financial, reference)
    if not results:
        print("No debt-ratio gaps in this run.")
        return
    out = Path(mkdtemp(prefix="debt_gap_audit_", dir=args.run))
    write(out / "debt_gap_audit.csv", list(results[0]), results)
    print(dict(Counter(row["status"] for row in results)))
    print("Code | Name | Quarter end | Status | Server ratio | Official ratio")
    for row in results:
        print(*(row[k] for k in ("code", "name", "period", "status", "server_ratio_pct", "official_ratio_pct")),
              sep=" | ")
    print(out / "debt_gap_audit.csv")


if __name__ == "__main__":
    main()
