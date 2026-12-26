"""Match external forecast evidence to missing slots in the server Q3 results."""

import argparse
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from tempfile import mkdtemp

from analyze_pharma20_official_events import number, read, write


def load_reports(path):
    reports = defaultdict(list)
    for row in read(path):
        key = row["종목코드"], row["대상분기"]
        publication = date.fromisoformat(row["리포트발간일"])
        # The file name can indicate later circulation than the report cover.
        dated_file = re.search(r"/(\d{4})(\d{2})(\d{2})_", row["출처"])
        if dated_file:
            publication = max(publication, date(*map(int, dated_file.groups())))
        reports[key].append(dict(publication=publication, broker=row["증권사"],
                                 accounting=row["회계기준"], url=row["출처"],
                                 consensus=number(row["인용_컨센서스_억원"]),
                                 individual=number(row["증권사_추정치_억원"])))
    return reports


def compare(events, snapshots, reports):
    output = []
    audit = Counter()
    for snapshot in snapshots:
        key = snapshot["code"], snapshot["period"]
        event = events[key]
        lead = int(snapshot["lead_days"])
        release = date.fromisoformat(event["release"])
        candidates = []
        for report in reports.get(key, []):
            gap = (release - report["publication"]).days
            if lead <= gap <= lead + 14 and report["consensus"] is not None:
                candidates.append(report)
        latest = sorted(candidates, key=lambda r: r["publication"], reverse=True)
        chosen = latest[0] if latest else None
        same_day = [r for r in latest if r["publication"] == chosen["publication"]] if chosen else []
        conflict = len({(r["consensus"], r["accounting"]) for r in same_day}) > 1
        if snapshot["status"] == "observed":
            status = "existing_value"
        elif snapshot["status"] == "conflicting":
            status = "server_conflict"
        elif conflict:
            status = "external_conflict"
        elif chosen:
            status = "external_candidate"
        else:
            status = "no_matching_consensus"
        audit[event["basis"], lead, status] += 1
        if chosen or key in reports:
            output.append(dict(code=key[0], name=event["name"], period=key[1], basis=event["basis"],
                               release=event["release"], lead_days=lead, status=status,
                               archived_forecast=snapshot["forecast"],
                               archived_forecast_date=snapshot["snapshot"],
                               archived_actual=event["actual"],
                               archived_actual_date=event["actual_day"],
                               q3_status=event["status"],
                               external_consensus=chosen["consensus"] if chosen and not conflict else None,
                               external_date=chosen["publication"] if chosen else "",
                               accounting=chosen["accounting"] if chosen else "",
                               source_urls=" | ".join(dict.fromkeys(r["url"] for r in same_day))))
    return output, audit


def brokerage_revisions(events, reports):
    observations = defaultdict(lambda: defaultdict(list))
    for key, rows in reports.items():
        if key not in events:
            continue
        release = date.fromisoformat(events[key]["release"])
        for row in rows:
            if row["publication"] < release and row["individual"] is not None and row["accounting"]:
                observations[key, row["broker"], row["accounting"]][row["publication"]].append(row)
    result = []
    for (key, broker, accounting), days in sorted(observations.items()):
        comparable = []
        for day, records in sorted(days.items()):
            if len({r["individual"] for r in records}) == 1:
                comparable.append((day, records[0]))
        for (first, before), (second, after) in zip(comparable, comparable[1:]):
            result.append(dict(code=key[0], name=events[key]["name"], period=key[1], broker=broker,
                               accounting=accounting, first_date=first, second_date=second,
                               first_value=before["individual"], second_value=after["individual"],
                               change=after["individual"] - before["individual"],
                               first_source=before["url"], second_source=after["url"]))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--q3", type=Path, required=True)
    parser.add_argument("--reports", type=Path, required=True)
    args = parser.parse_args()
    events = {(r["code"], r["period"]): r for r in read(args.q3 / "forecast_events.csv")}
    snapshots = list(read(args.q3 / "forecast_snapshots.csv"))
    pairs = {(r["code"], r["period"], r["lead_days"]) for r in snapshots}
    if len(pairs) != 4 * len(events) or len(pairs) != len(snapshots) or not events:
        raise SystemExit("Expected four unique snapshot slots per Q3 event.")
    reports = load_reports(args.reports)
    output, audit = compare(events, snapshots, reports)
    revisions = brokerage_revisions(events, reports)
    out = Path(mkdtemp(prefix="naver_forecast_match_", dir=args.q3))
    fields = ("code name period basis release lead_days status archived_forecast "
              "archived_forecast_date archived_actual archived_actual_date q3_status "
              "external_consensus external_date accounting source_urls").split()
    write(out / "naver_match_audit.csv", fields, output)
    fields = ("code name period broker accounting first_date second_date first_value "
              "second_value change first_source second_source").split()
    write(out / "same_broker_revisions.csv", fields, revisions)
    counts = [dict(basis=basis, lead_days=lead, status=status, count=count)
              for (basis, lead, status), count in sorted(audit.items())]
    write(out / "naver_match_counts.csv", ["basis", "lead_days", "status", "count"], counts)
    for basis in ("direct", "periodic"):
        for lead in (90, 60, 30, 1):
            print(basis, lead, "external candidates:", audit[basis, lead, "external_candidate"])
    direct_last = [r for r in output if r["basis"] == "direct" and r["lead_days"] == 1
                   and r["status"] == "external_candidate"]
    print("Direct last-forecast candidates with archived actual:",
          sum(bool(r["archived_actual"]) for r in direct_last))
    print("Same-broker revisions:", len(revisions))
    print("Check external and archived accounting basis before calculating supplemented errors.")
    print(out)


if __name__ == "__main__":
    main()
