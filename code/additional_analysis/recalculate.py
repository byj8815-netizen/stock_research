"""Run the post-presentation calculations using archived local inputs."""
import argparse
import base64
import csv
import gzip
import hashlib
import io
import json
import re
from pathlib import Path

import numpy as np

from market import ranks, sectors, volume
from financial import margins, earnings, forecasts, debt, pbr

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


class Inputs:
    def __init__(self, folders):
        self.folders = folders
        self.hashes = {}

    def read_bytes(self, name):
        path = next((p / name for p in self.folders if (p / name).is_file()), None)
        if path is None:
            raise FileNotFoundError(f"{name} 파일이 없습니다. --input 폴더를 확인하세요.")
        data = path.read_bytes()
        self.hashes[name] = hashlib.sha256(data).hexdigest()
        return data

    def read(self, name, encoding="utf-8-sig"):
        data = self.read_bytes(name)
        # Canonical submission CSVs use UTF-8-SIG; older KRX copies use CP949.
        return data.decode("utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else encoding)

    def csv(self, name, encoding="utf-8-sig"):
        return list(csv.DictReader(self.read(name, encoding).splitlines(keepends=True)))


class Panel:
    def __init__(self, inputs):
        # Prefer the first folder containing either panel format.
        folder = next((p for p in inputs.folders if
                       (p / "price_panel.npz").is_file() or
                       (p / "volume_price_lead_lag.html").is_file()), None)
        if folder is not None and (folder / "price_panel.npz").is_file():
            with np.load(io.BytesIO(inputs.read_bytes("price_panel.npz")), allow_pickle=False) as bundle:
                self.dates = bundle["dates"]
                stocks = bundle["stocks"]
                data = bundle["values"]
        else:
            self.dates, stocks, data = archived_panel(inputs.read("volume_price_lead_lag.html"))
        self.codes, self.names, market, self.industry = stocks.T
        self.index = {c: i for i, c in enumerate(self.codes)}
        self.day = {d: i for i, d in enumerate(self.dates)}
        self.gap = self.day["2025-08-01"]
        n = len(self.dates)
        if (len(self.index), n) != (2586, 550) or self.dates[self.gap-1] != "2025-07-01":
            raise ValueError("보고서의 2,586종목 × 550일 패널과 다릅니다.")
        self.close, self.vol = data.reshape(-1, 2, n).astype(float).transpose(1, 0, 2)
        a, v = self.close, self.vol
        with np.errstate(invalid="ignore", divide="ignore"):
            r = a[:, 1:] / a[:, :-1] - 1
        valid = (a > 0) & (v >= 0)
        ok = valid[:, 1:] & valid[:, :-1] & (abs(r) <= .5)
        ok &= ((v[:, 1:] * v[:, :-1]) > 0) | (abs(r) <= 1e-10)
        self.r = np.where(ok, r, np.nan)
        listed = np.isin(np.char.upper(market), ["코스피", "코스닥", "KOSPI", "KOSDAQ", "KOSDAQ GLOBAL"])
        groups = {}
        for s in sorted(set(self.industry) - {"", "미분류"}):
            rows = self.r[listed & (self.industry == s)]
            if np.isfinite(rows).sum(axis=0).min() >= 5:
                groups[str(s)] = np.nanmean(rows, axis=0)
        if len(groups) != 41:
            raise ValueError("고정 업종 수가 41개와 다릅니다.")
        self.labels = list(groups)
        self.panel = np.array(list(groups.values()))
        self.market = self.panel.mean(axis=0)


def archived_panel(html):
    # Parse numeric payload only. Never execute archived JavaScript.
    m = re.search(r'const M=(\{[^\n]*?\}), PACK="([A-Za-z0-9+/=]+)";', html)
    if not m:
        raise ValueError("시세 패널 M, PACK을 찾지 못했습니다.")
    meta = json.loads(m[1])
    dates = np.array(meta["dates"])
    stocks = np.array(meta["stocks"])[:, :4]
    values = np.frombuffer(gzip.decompress(base64.b64decode(m[2])), dtype="<f4")
    return dates, stocks, values.reshape(-1, 2, len(dates))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", action="append", type=Path, default=[], help="입력 폴더. 여러 번 지정 가능")
    parser.add_argument("--output", type=Path, default=ROOT / "outputs" / "additional_analysis")
    args = parser.parse_args()
    out = args.output.resolve()
    if out.is_relative_to(Path("/mnt/data/stock").resolve()):
        parser.error("원본 경로에는 저장할 수 없습니다.")
    inputs = Inputs(args.input + [ROOT / "data" / "processed" / "repro_data", ROOT / "data" / "processed", HERE / "data", ROOT / "docs" / "presentations"])
    panel = Panel(inputs)
    results = {}
    for fn in [ranks, sectors, volume, margins, earnings, forecasts, debt, pbr]:
        results.update(fn(inputs, panel))
    results["input_sha256"] = inputs.hashes
    payload = json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False,
                         default=lambda x: x.item()) + "\n"
    out.mkdir(parents=True, exist_ok=True)
    target = out / "recalculated.json"
    target.write_text(payload, encoding="utf-8")
    print(target)


if __name__ == "__main__":
    main()
