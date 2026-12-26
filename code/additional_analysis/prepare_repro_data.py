"""Export the numerical input bundle from the original archived analysis files."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

from recalculate import ROOT, Inputs, archived_panel


TABLES = (
    "margin_events.csv",
    "pharma_sector_margin_price_recovered_windows.csv",
    "pharma_sector_margin_gap_review.csv",
    "pharma_sector_calendar.csv",
    "q2_event_audit.csv",
    "forecast_events.csv",
    "pharma_sector_low_pbr_results.csv",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "processed" / "repro_data")
    args = parser.parse_args()
    dest = args.output.resolve()
    inputs = Inputs([p.resolve() for p in args.input])
    if dest.is_relative_to(Path("/mnt/data/stock").resolve()) or dest in inputs.folders:
        parser.error("Choose a separate output directory.")
    dates, stocks, values = archived_panel(inputs.read("volume_price_lead_lag.html"))
    tables = {name: inputs.read_bytes(name) for name in TABLES}
    snapshots = {name: inputs.csv(name, "cp949") for name in ("krx_20240327.csv", "krx_20260902.csv")}
    dest.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(dest / "price_panel.npz", dates=dates, stocks=stocks, values=values)
    for name, data in tables.items():
        (dest / name).write_bytes(data)
    for name, rows in snapshots.items():
        fields = ["종목코드", "종목명", "시장구분", "시가총액"]
        with (dest / name).open("w", encoding="cp949", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
    names = ["price_panel.npz", *tables, *snapshots]
    manifest = {
        "description": "Numerical panel and event tables for code/additional_analysis/recalculate.py",
        "panel_shape": list(values.shape),
        "first_date": str(dates[0]),
        "last_date": str(dates[-1]),
        "source_sha256": inputs.hashes,
        "files": {name: {
            "bytes": (dest / name).stat().st_size,
            "sha256": hashlib.sha256((dest / name).read_bytes()).hexdigest(),
        } for name in names},
    }
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"{len(names)} inputs, {sum(f['bytes'] for f in manifest['files'].values()):,} bytes")


if __name__ == "__main__":
    main()
