"""Validate the archived analysis panel and apply the return cleaning rules."""
import sys
import json
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
OUT = ROOT / "outputs" / "final"
sys.path.insert(0, str(ROOT / "code" / "additional_analysis"))
from recalculate import Panel, Inputs


if __name__ == "__main__":
    panel = Panel(Inputs([OUT, DATA]))
    info = {
        "stocks": len(panel.codes), "quote_dates": len(panel.dates),
        "valid_quote_pairs": int(((panel.close > 0) & (panel.vol >= 0)).sum()),
        "industries": len(panel.labels), "return_dates": int(panel.panel.shape[1]),
        "gap_before": str(panel.dates[panel.gap - 1]), "gap_after": str(panel.dates[panel.gap]),
    }
    assert info["stocks"] == 2586 and info["industries"] == 41
    (OUT / "quality.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    print(info)
