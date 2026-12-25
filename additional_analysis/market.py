"""Q1–Q4. Returns in percent, differences in percentage points."""
from collections import defaultdict

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as windows


def ranks(src, p):
    industry = {r["code"]: r["sector"] for r in src.csv("volume_report_sectors.csv")}
    rank, share = [], []
    for day in ("20240327", "20260902"):
        rows = [r for r in src.csv(f"krx_{day}.csv", "cp949") if r["시장구분"] != "KONEX"]
        rows.sort(key=lambda r: (-int(r["시가총액"]), r["종목코드"]))
        rank.append({r["종목코드"]: i for i, r in enumerate(rows, 1)})
        cap = [int(r["시가총액"]) for r in rows]
        share.append(100 * sum(c for r, c in zip(rows, cap)
                               if industry.get(r["종목코드"]) == "제약") / sum(cap))
    a, b = rank
    moves = defaultdict(list)
    for code in a.keys() & b.keys():
        moves[industry.get(code, "미분류")].append(abs(a[code] - b[code]))
    retention = {n: len(set(list(a)[:n]) & set(list(b)[:n])) for n in (10, 30, 50)}
    entrants = [[r["종목명"], industry.get(r["종목코드"]), a.get(r["종목코드"]), j]
                for j, r in enumerate(rows[:30], 1) if a.get(r["종목코드"], 31) > 30]
    return {"Q1": dict(counts=[len(a), len(b), len(a.keys() & b.keys())],
                       retained=retention, expected30=900 / len(b), entrants=entrants,
                       pharma_share_pct=share,
                       median_move=np.median(sum(moves.values(), [])),
                       sector_median={s: np.median(moves[s]) for s in sorted(moves)})}


def sectors(src, p):
    x, m = p.panel, p.market
    u = p.labels.index("제약")
    pairs = np.triu_indices(len(x), 1)
    q2, q3 = {}, {}
    for key, a in [("full", x), ("omit_gap", np.delete(x, p.gap - 1, axis=1))]:
        cr = 100 * (np.prod(1 + a, axis=1) - 1)
        rho = (np.corrcoef(a).sum(axis=1) - 1) / (len(a) - 1)
        for result, values in [(q2, cr), (q3, rho)]:
            result[key] = dict(mean=values.mean(), pharma=values[u],
                               rank=1 + (values > values[u]).sum(),
                               sectors=dict(zip(p.labels, values)))
    # Align window ends so that only the length varies.
    for w in (30, 45, 60):
        cr = windows(1 + x, w, axis=1).prod(axis=2)[:, 60-w:] - 1
        d = 100 * cr.std(axis=0)
        means = windows(d, 60).mean(axis=1)
        diff = means[-1] - means[0]
        q2[w] = dict(first=means[0], last=means[-1], diff=diff)
        if w == 60:
            # A mean of 60 consecutive 60-day statistics spans 119 returns.
            i, j = np.triu_indices(len(means), k=119)
            delta = abs(means[j] - means[i])
            q2["baseline"] = dict(n=len(delta), mean=delta.mean(),
                                  exceed_pct=100 * (delta >= abs(diff)).mean())
    rolling = np.array([np.corrcoef(a)[pairs].mean() for a in windows(x, 60, axis=1).transpose(1, 0, 2)])
    q3["rolling"] = dict(n=len(rolling), first=rolling[0], last=rolling[-1],
                         first60=rolling[:60].mean(), last60=rolling[-60:].mean(),
                         minimum=rolling.min(), maximum=rolling.max())
    for share in (5, 10, 15):
        shock = abs(m) >= np.percentile(abs(m), 100-share)
        q3[share] = {}
        for key, mask in {"normal": ~shock, "shock": shock, "up": shock & (m > 0),
                          "down": shock & (m < 0)}.items():
            matrix = np.corrcoef(x[:, mask])
            r = matrix[pairs]
            stats = dict(n=mask.sum(), mean=r.mean(), pharma=np.delete(matrix[u], u).mean())
            if share == 10:
                delta = m[mask].var(ddof=1) / m[~shock].var(ddof=1) - 1
                stats.update(delta=delta, adjusted=(r / np.sqrt(1 + delta * (1-r*r))).mean())
            q3[share][key] = stats
    return {"Q2": q2, "Q3": q3}


def volume(src, p):
    a, v = p.close, p.vol
    valid = (a > 0) & (v > 0)
    # Column t in valid is a quote, column t in step links t to t+1.
    step = valid[:, 1:] & valid[:, :-1] & np.isfinite(p.r)
    history = windows(step, 20, axis=1).all(axis=2)
    prev = windows(v[:, :-1], 20, axis=1).mean(axis=2)
    ratio = np.divide(v[:, 20:], prev, out=np.zeros_like(prev), where=history)
    q4 = {}
    for c in (2, 3, 5):
        i, t = np.where(ratio >= c)
        t += 20
        q4[c] = dict(events=len(t))
        for h in (5, 10, 20):
            enough = t + h < a.shape[1]
            k, j = i[enough], t[enough]
            ok = windows(step, h, axis=1).all(axis=2)[k, j]
            k, j = k[ok], j[ok]
            ret = 100 * (a[k, j+h] / a[k, j] - 1)
            result = dict(short=(~enough).sum(), invalid=(~ok).sum())
            for label, mask in {"full": np.ones(len(j), bool), "pharma": p.industry[k] == "제약",
                                "omit_gap": (j-20 >= p.gap) | (j+h < p.gap)}.items():
                result[label] = dict(n=mask.sum(), stocks=len(np.unique(k[mask])),
                                     mean=ret[mask].mean(), mean_abs=abs(ret[mask]).mean())
            q4[c][h] = result
    return {"Q4": q4}
