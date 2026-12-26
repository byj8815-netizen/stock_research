"""Check the reported sample sizes and rounded estimates against a fresh run."""
import argparse
import json
from pathlib import Path

# A slash separates keys because some thresholds contain decimal points.
EXPECTED = {
    "Q1/counts": [2674, 2765, 2496], "Q1/retained/30": 20, "Q1/median_move": 194,
    "Q1/pharma_share_pct/0": 6.52, "Q1/pharma_share_pct/1": 3.36,
    "Q2/full/pharma": -17.74, "Q2/full/rank": 33, "Q2/omit_gap/rank": 33,
    "Q2/omit_gap/mean": 17.46, "Q2/baseline/n": 48828, "Q2/baseline/exceed_pct": 84.85,
    "Q2/30/diff": 3.08, "Q2/45/diff": 3.70, "Q2/60/diff": 2.88,
    "Q3/rolling/first60": .566, "Q3/rolling/last60": .715,
    "Q3/rolling/minimum": .262, "Q3/rolling/maximum": .759,
    "Q3/5/down/mean": .635, "Q3/10/normal/mean": .394, "Q3/10/down/mean": .624,
    "Q3/10/down/adjusted": .382, "Q3/15/down/mean": .616,
    "Q4/2/events": 111949, "Q4/2/10/full/n": 108010, "Q4/2/10/full/mean": .525,
    "Q4/3/10/full/mean": .096, "Q4/5/10/full/mean": -.379,
    "Q4/2/20/pharma/mean": -.99, "Q4/2/10/omit_gap/n": 102811,
    "Q5/up/n": 640, "Q5/down/n": 612, "Q5/matched20_up/n": 617,
    "Q5/matched20_down/n": 585, "Q5/matched20_gap": 1.11, "Q5/matched60_gap": .72,
    "Q6/delay_days/median": 26, "Q6/full/counts": [48, 47], "Q6/full/gap/5": 3.59,
    "Q6/full/gap/10": 2.98, "Q6/omit_gap/n": 93, "Q6/omit_gap/gap/10": 3.45,
    "Q6/full/first_stable/1.0": None, "Q6/omit_gap/first_stable/1.0": None,
    "Q7/direct/n": 96, "Q7/direct/median_abs": 61.5, "Q7/all/n": 219,
    "Q7/direct/ranking/삼성바이오로직스/median": 359, "Q7/direct/ranking/셀트리온/median": 346,
    "Q8/median_debt": 45.65, "Q8/5/low": 2.85, "Q8/10/high": 2.59, "Q8/15/high": 2.58,
    "Q9/1/n": 37, "Q9/1/valid": 36, "Q9/1/resolved": 0, "Q9/0.8/n": 23,
    "Q9/1/roe/양수/median": -22.74, "Q9/1/roe/음수/median": -37.44,
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file", nargs="?", type=Path,
                        default=Path(__file__).resolve().parents[2] / "outputs" / "additional_analysis" / "recalculated.json")
    result = json.loads(parser.parse_args().file.read_text(encoding="utf-8"))
    errors = []
    for path, target in EXPECTED.items():
        actual = result
        for part in path.split("/"):
            actual = actual[int(part)] if isinstance(actual, list) else actual[part]
        if isinstance(target, float):
            digits = 3 if path.startswith("Q3/") or path.endswith("/10/full/mean") else 2
            actual = round(actual, digits)
        if actual != target:
            errors.append(f"{path} expected {target}, got {actual}")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"PASS {len(EXPECTED)} checks (Q1-Q9)")


if __name__ == "__main__":
    main()
