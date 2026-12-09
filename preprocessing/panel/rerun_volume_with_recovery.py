#!/usr/bin/env python3
"""Run the original volume analysis with the verified seven-day recovery."""

from argparse import ArgumentParser, Namespace
from ast import literal_eval
from pathlib import Path
import json
import re
import runpy
from tempfile import mkdtemp

import pandas as pd


HOME = Path.home()
BASELINE = HOME / "stock_analysis/full_volume_research/full_baseline_20261115"
RECOVERY = HOME / "stock_analysis/recovery_7days_20261123_144114_5dw9b2j8/recovered_7days.csv"
SOURCE = Path(__file__).with_name("stock_full_volume_research.py")
TARGETS = set("2024-09-04 2024-09-11 2024-10-15 2024-10-18 2024-11-21 2024-11-22 2025-08-08".split())


def read(path):
    return pd.read_csv(path, dtype={"code": str}, encoding="utf-8-sig", low_memory=False)


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("Original analysis differs at: " + old)
    return source.replace(old, new, 1)


def load_analysis():
    source = SOURCE.read_text(encoding="utf-8-sig")
    start = source.index("def analyze(")
    end = source.index("\ndef main(", start)
    analyze = source[start:end]
    analyze = replace_once(
        analyze, "audit['usable']=~(audit['partial']|audit['stale_only'])",
        """if not audit.index.equals(saved_quality.index):
        raise ValueError('Baseline calendar differs from saved settings')
    audit[['partial','stale_only']] = saved_quality[['partial','stale_only']]
    audit.loc[sorted(restored_dates), ['partial','stale_only']] = False
    audit['usable']=~(audit['partial']|audit['stale_only'])""")
    horizon_loops = list(re.finditer(
        r"(?m)^    for\s+h\s+in\s+(\[[0-9, \t]+\]|\([0-9, \t]+\))\s*:[ \t]*\n"
        r"(?=        path_ok\s*=)", analyze))
    if len(horizon_loops) != 1:
        raise ValueError("Could not identify the original return loop (for h ... followed by path_ok)")
    loop = horizon_loops[0]
    horizons = tuple(literal_eval(loop.group(1)))
    if not horizons or any(type(h) is not int or h <= 0 for h in horizons):
        raise ValueError("Invalid return horizons in original script")
    fixed_event_logic = """    if fixed_events is not None:
        keys = pd.MultiIndex.from_frame(panel[['code','collection_date']])
        ratios = fixed_events.reindex(keys).to_numpy()
        selected = pd.notna(ratios)
        if selected.sum() != len(fixed_events):
            raise ValueError('Could not locate every baseline event in the restored panel')
        panel.loc[selected,'volume_ratio'] = ratios[selected]
        panel['event_eligible'] = selected & panel['valid_trade'] & ~panel['discontinuity']
"""
    analyze = analyze[:loop.start()] + fixed_event_logic + analyze[loop.start():]
    analyze = replace_once(
        analyze, "events=panel[panel['event_eligible'] & panel['volume_ratio'].ge(2)].copy()",
        """event_mask = (panel['event_eligible'] & panel['volume_ratio'].ge(2)
                  if fixed_events is None else selected)
    events=panel[event_mask].copy()""")
    return analyze, horizons


def stage_shards(run, dates, recovery, use_krx_volume):
    shards = run / "daily_shards"
    shards.mkdir(parents=True)
    for day in dates:
        original = BASELINE / "daily_shards" / (day + ".csv")
        dest = shards / original.name
        if day not in TARGETS:
            dest.symlink_to(original)
            continue
        frame = read(original)
        replacement = recovery.loc[recovery["date"].eq(day)].set_index("code").copy()
        is_existing = replacement["origin"].eq("existing")
        if set(frame["code"]) != set(replacement.index[is_existing]):
            raise ValueError("Existing code set does not match recovery: " + day)
        volume = replacement["volume"].copy()
        if not use_krx_volume:
            volume = pd.to_numeric(replacement["original_volume"], errors="coerce").fillna(volume)
        staged = pd.DataFrame({
            "collection_date": day, "trading_date": day,
            "code": replacement.index, "name": replacement["name"],
            "market": replacement["market"], "close": replacement["close"],
            "volume": volume,
            "status": volume.gt(0).map({True: "TRADED_VALID", False: "ZERO_VOLUME_NO_TRADE"}),
            "flags": "", "source_file": replacement["source_file"],
        })
        staged.to_csv(dest, index=False, encoding="utf-8-sig")


def main():
    global BASELINE, RECOVERY, SOURCE
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--recovery", type=Path, default=RECOVERY)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parent / "baseline/stock_full_volume_research.py")
    parser.add_argument("--helper", type=Path, default=Path(__file__).resolve().parents[1] / "quote_validation/step09b1_build_small_timeseries.py")
    args_cli = parser.parse_args()
    BASELINE, RECOVERY, SOURCE = args_cli.baseline, args_cli.recovery, args_cli.source
    patched, horizons = load_analysis()
    original = runpy.run_path(str(SOURCE))
    settings = json.loads((BASELINE / "settings.json").read_text(encoding="utf-8-sig"))
    dates = settings["dates"]
    quality = read(BASELINE / "collection_quality.csv").set_index("date")
    quality = quality.reindex(dates)
    for column in ("partial", "stale_only", "usable"):
        if quality[column].isna().any() or set(quality[column]) - {True, False}:
            raise ValueError("Invalid baseline calendar column: " + column)
    if not TARGETS <= set(quality.index[quality["partial"] & ~quality["stale_only"]]):
        raise ValueError("Restored days must be partial and non-stale in the baseline")
    recovery = read(RECOVERY)
    if (len(recovery) != 16653 or set(recovery["date"]) != TARGETS
            or recovery.duplicated(["date", "code"]).any()
            or not recovery["close"].gt(0).all() or not recovery["volume"].ge(0).all()):
        raise ValueError("Recovery data failed validation")
    master_path = Path(settings["master"])
    helper = original["module"](args_cli.helper, "recovery_master_helper")
    codes = sorted(helper.read_master(master_path)[0])
    if settings["max_codes"]:
        codes = codes[:settings["max_codes"]]
    if len(codes) != settings["codes"] or not set(recovery["code"]) <= set(codes):
        raise ValueError("Master universe does not match baseline and recovery")
    master = pd.read_csv(master_path, dtype=str, encoding="utf-8-sig").fillna("")
    markets = dict(zip(master["code"], master["master_market"]))
    baseline = read(BASELINE / "volume_spike_events.csv")
    baseline["collection_date"] = pd.to_datetime(baseline["collection_date"], errors="raise")
    fixed = baseline.set_index(["code", "collection_date"], verify_integrity=True)["volume_ratio"]
    args = Namespace(**{**settings, "bootstrap": 500})
    output = Path(mkdtemp(prefix="volume_recovery_analysis_", dir=str(BASELINE.parent)))
    print("Output:", output, flush=True)
    comparison = []

    def record(label, events):
        for h in horizons:
            returns = events["ret_{}d".format(h)].dropna()
            comparison.append(dict(scenario=label, horizon=h, event_count=len(events),
                                   return_count=len(returns), mean_pct=returns.mean() * 100))

    record("baseline", baseline)
    for label, fixed_events in (("fixed_events", fixed), ("krx_volume", None)):
        print("Running:", label, flush=True)
        run = output / label
        stage_shards(run, dates, recovery, use_krx_volume=fixed_events is None)
        namespace = dict(original, saved_quality=quality, restored_dates=TARGETS, fixed_events=fixed_events)
        exec(compile(patched, str(SOURCE), "exec"), namespace)
        namespace["analyze"](args, run, quality.reset_index(), list(map(Path, dates)), codes, markets)
        events = read(run / "volume_spike_events.csv")
        if fixed_events is not None and len(events) != len(baseline):
            raise ValueError("Fixed event count changed")
        record(label, events)
    report = pd.DataFrame(comparison)
    report.to_csv(output / "comparison.csv", index=False, encoding="utf-8-sig")
    print(report.to_string(index=False))
    print(output / "comparison.csv")


if __name__ == "__main__":
    main()
