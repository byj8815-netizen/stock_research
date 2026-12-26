"""Recalculate the nine questions using the submitted tables and numeric panel."""
import sys
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
OUT = ROOT / "outputs" / "final"
sys.path.insert(0, str(ROOT / "code" / "additional_analysis"))
from recalculate import Inputs, Panel
from market import ranks, sectors, volume
from financial import margins, earnings, forecasts, debt, pbr


if __name__ == "__main__":
    inputs = Inputs([OUT, DATA, ROOT / "docs" / "presentations"])
    panel = Panel(inputs)
    results = {}
    for fn in (ranks, sectors, volume, margins, earnings, forecasts, debt, pbr):
        results.update(fn(inputs, panel))
    results["input_sha256"] = inputs.hashes
    target = OUT / "recalculated.json"
    target.write_text(json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False,
                                default=lambda x: x.item()) + "\n", encoding="utf-8")
    print(target)
