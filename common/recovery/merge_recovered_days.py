"""Combine the validated pilot and batch KRX recovery outputs."""

from argparse import ArgumentParser
import csv
from pathlib import Path


COUNTS = {
    "2024-09-04": 721, "2024-09-11": 1411, "2024-10-15": 1595,
    "2024-10-18": 903, "2024-11-21": 1623, "2024-11-22": 1705,
    "2025-08-08": 1335,
}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", type=Path, required=True)
    parser.add_argument("--batch", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows, seen, fields = [], set(), None
    for day, expected in COUNTS.items():
        path = args.pilot if day == "2024-11-22" else args.batch / f"recovered_{day.replace('-', '')}.csv"
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            if fields is None:
                fields = reader.fieldnames
            if reader.fieldnames != fields or not {"date", "code", "origin"} <= set(fields or []):
                raise ValueError(f"Incompatible recovery CSV: {path}")
            daily = list(reader)
        if sum(row["origin"] == "missing_raw_file" for row in daily) != expected:
            raise ValueError(f"{day}: unexpected recovery count")
        for row in daily:
            key = row["date"], row["code"]
            if key[0] != day or not key[1] or key in seen:
                raise ValueError(f"Invalid or duplicate key: {key}")
            seen.add(key)
        rows.extend(daily)
    if len(rows) != 16653:
        raise ValueError(f"Unexpected combined row count: {len(rows)}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows):,} rows | {sum(COUNTS.values()):,} recovered")
    print(args.output)


if __name__ == "__main__":
    main()
