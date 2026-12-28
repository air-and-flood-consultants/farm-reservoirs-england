"""A second look at the rain cases, over every winter since 1990/91. Added after the first results, so it decides nothing that the tool shows.

    python scripts/evaluate_rain_long.py

The last twelve winters hold too few dry ones. Here the winters are cut into three blocks of twelve. For each block all settings, also keep and
fade, are chosen on the other two, and then the winters of the block are scored. Each winter is compared with all others, also later ones, which
real use cannot do. It adds "rain_cases_long" to results/metrics.json. Run it after scripts/evaluate_rain.py.
"""

from __future__ import annotations

import json
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
from evaluate_rain import CASES, DATES, FULL, GRID, LEVELS, ROOT, all_days, case_of, gain, score, scores, tables
from farm_reservoirs.model import FADE, KEEP, SEASON_LAST, rain_case, replay, state, weighted_quantile

BLOCKS = {"1990 to 2001": range(1990, 2002), "2002 to 2013": range(2002, 2014), "2014 to 2025": range(2014, 2026)}
PAIRS = [(0.0, 5)] + [(k, f) for k in KEEP[1:] for f in FADE]
FOUR = list(DATES.items())[:4]


def cases(row, r):
    """Each winter, date and rain case at one gauge, with all the other winters to replay."""
    a, first = tables.winters(row)
    a = a[: 2026 - first]
    rain, _ = tables.rain(r["region"])
    ok = np.isfinite(a).all(1)
    h = np.log([r[q] for q in LEVELS])
    for name, day in FOUR:
        fell = rain[:, day + 1 : SEASON_LAST + 1].sum(1)
        for t in np.flatnonzero(ok):
            other = np.arange(len(a)) != t
            real = fell[t] / fell[other].mean()
            use = other & ok
            truth = (a[t, day + 1 : SEASON_LAST + 1][None, :] > h[:, None]).sum(1)
            yield first + t, name, day, real, fell[use] / fell[other].mean(), a[use], state(a[t], day), truth, h


def pairs_loss(job):
    out = np.zeros((3, len(PAIRS)))
    for year, _, day, _, _, past, now, truth, h in cases(*job):
        days = np.array([[(x > q).sum(1) for q in h] for x in (replay(past, now, day, k, f) for k, f in PAIRS)])
        v = np.sort(days, -1).astype(float)
        m = v.shape[-1]
        spread = 2 * (v * (2 * np.arange(1, m + 1) - m - 1)).sum(-1) / (m * (m - 1))
        out[(year - 1990) // 12] += (np.abs(v - truth[None, :, None]).mean(-1) - 0.5 * spread).sum(1)
    return out


def rain_loss(job):
    """Error of every rain setting, by block of the held-out winters (rows) and block of the scored winter, for that block's own keep and fade."""
    row, r, pair = job
    out = np.zeros((3, 3, len(GRID)))
    for year, _, day, real, share, past, now, truth, h in cases(row, r):
        case, b = case_of(real), (year - 1990) // 12
        if case:
            for held in range(3):
                if held != b:
                    out[held, b] += scores(all_days(replay(past, now, day, *pair[held]), share, case, h), truth, share, case).sum(1)
    return out


def test(job):
    row, r, pair, chosen = job
    out = []
    for year, name, day, real, share, past, now, truth, h in cases(row, r):
        case, b = case_of(real), (year - 1990) // 12
        if not case:
            continue
        ahead = replay(past, now, day, *pair[b])
        x, u = rain_case(ahead, share, case, *chosen[b])
        for lev, q, y in zip(LEVELS, h, truth):
            mine, base = (x > q).sum(1), (ahead > q).sum(1)
            lo, mid, hi = weighted_quantile(mine, u, [0.1, 0.5, 0.9])
            out.append((row, year, name, case, lev, score(mine, u, y), score(base, np.ones(len(base)), y), float(lo - 0.5 <= y <= hi + 0.5), mid - y))
    return out


def main():
    start = time.time()
    g = tables.gauges().reset_index(drop=True).merge(tables.regions().reset_index(), on="id", how="left", validate="one_to_one")
    rec = [r[[*LEVELS, "region"]].to_dict() for _, r in g.iterrows()]
    speed = np.where(g.kind < 3, "slow", np.where(g.kind > 6, "fast", "middle"))
    third = list(range(0, len(g), 3))  # settings are chosen on every third gauge, which saves time; all gauges are tested
    with ProcessPoolExecutor(4) as pool:
        a = np.array(list(pool.map(pairs_loss, [(i, rec[i]) for i in third], chunksize=4)))
        kind = g.kind.to_numpy()[third]
        pair = {}
        for b in range(3):
            loss = a[:, [x for x in range(3) if x != b]].sum(1)
            for k in range(10):
                pair[b, k] = PAIRS[loss[kind == k].sum(0).argmin()]
        print(f"keep and fade chosen, {time.time() - start:.0f} s", flush=True)
        mine = lambda i: [pair[b, g.kind[i]] for b in range(3)]  # noqa: E731
        c = np.array(list(pool.map(rain_loss, [(i, rec[i], mine(i)) for i in third], chunksize=4)))
        chosen = {(b, s): GRID[c[speed[third] == s][:, b].sum((0, 1)).argmin()] for b in range(3) for s in ("slow", "middle", "fast")}
        print(chosen, f"{time.time() - start:.0f} s", flush=True)
        rows = [x for k in pool.map(test, [(i, rec[i], mine(i), [chosen[b, speed[i]] for b in range(3)]) for i in range(len(g))], chunksize=8) for x in k]
    t = pd.DataFrame(rows, columns="row winter date case level cases_method outlook inside miss".split())
    t["region"] = g.region.to_numpy()[t.row]
    brief = lambda k: {**gain(k), "likely_range_holds": round(float(k.inside.mean()), 3), "middle_too_high_by": round(float(k.miss.mean()), 1)}  # noqa: E731
    gone = lambda x: f"{x:.0%}".rstrip("%")  # noqa: E731
    out = {"england": {gone(x): sample(t[t.case == x], brief) for x in CASES}, "by_region": {r: {gone(x): sample(t[(t.region == r) & (t.case == x)], brief) for x in CASES} for r in FULL}}
    m = json.loads((ROOT / "results/metrics.json").read_text())
    m["rain_cases_long"] = out
    (ROOT / "results/metrics.json").write_text(json.dumps(m, indent=1))
    for name, d in [("england", out["england"]), *out["by_region"].items()]:
        for x, v in d.items():
            print(name, x, v)
    print(f"{time.time() - start:.0f} s")


def sample(k, brief):
    if k.empty:
        return {"winters": 0}
    return {**brief(k), "which": sorted(int(y) for y in k.winter.unique())}


if __name__ == "__main__":
    main()
