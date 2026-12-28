"""Test the three rain cases (60, 80 and 100% of usual rain for the rest of the winter) on the last twelve winters.

    python scripts/evaluate_rain.py

Run it after scripts/evaluate.py. It adds "rain_cases" to results/metrics.json and writes data/rain_tests.json. First the settings are chosen
on winters up to 2013/14; only then are the test winters opened. In the test each winter is given the case it really had. That is
hindsight: it shows if the answer is right when the rain is as supposed, not that anybody can know the rain.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from itertools import combinations
from math import factorial
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from farm_reservoirs import tables  # noqa: E402
from farm_reservoirs.model import SEASON_LAST, rain_case, rain_share, replay, state, weighted_quantile  # noqa: E402

TRAIN_TO, TEST = 2013, range(2014, 2026)
DATES = {"1 November": 32, "1 December": 62, "1 January": 93, "1 February": 124, "1 March": 152}  # 1 March is scored apart
LEVELS = ("q20", "q30", "q50", "q70")
CASES = {0.6: (0.5, 0.7), 0.8: (0.7, 0.9), 1.0: (0.9, 1.1)}
PULL, LAG, WIDTH = (0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0), (10, 40), (0.1, 0.15, 0.2, 0.3, 0.5, 100.0)  # width 100: all winters count the same
GRID = [(p, g, w) for p in PULL for g in (LAG if p else LAG[:1]) for w in WIDTH]
MOVES = list(dict.fromkeys((p, g) for p, g, _ in GRID))
POWER = (0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5)
FULL = ["SEEP", "SWEP", "CEP", "NWEP", "NEEP"]
NAMES = {"SEEP": "south east region", "SWEP": "south west region", "CEP": "central region", "NWEP": "north west region", "NEEP": "north east region"}
MIN_WINTERS = 3


def case_of(share):
    return next((c for c, (lo, hi) in CASES.items() if lo <= share < hi), None)


def score(x, w, y):
    """CRPS in days of outcomes ``x`` with weights ``w``; the same as in evaluate.py when all weights are equal."""
    o = np.argsort(x, kind="stable")
    v, u = np.asarray(x, float)[o], np.asarray(w, float)[o]
    u = u / u.sum()
    before = np.cumsum(u) - u
    spread = 2 * np.sum(u * v * (before - (1 - before - u)))  # the mean gap between two outcomes
    return float(np.sum(u * np.abs(v - y)) - 0.5 * spread / (1 - np.sum(u**2)))


def scores(days, truth, share, case):
    """The same as score, for many settings at once: ``days`` holds moves x levels x winters. Returns settings (as GRID) x levels."""
    o = np.argsort(days, axis=-1, kind="stable")
    v = np.take_along_axis(days, o, -1).astype(float)
    y = truth[None, :, None]
    by = {}
    for w in WIDTH:
        u = np.exp(-0.5 * ((share - case) / w) ** 2)
        u = (u / u.sum())[o]
        before = np.cumsum(u, -1) - u
        spread = 2 * (u * v * (before - (1 - before - u))).sum(-1)
        by[w] = (u * np.abs(v - y)).sum(-1) - 0.5 * spread / (1 - (u**2).sum(-1))
    return np.array([by[w][MOVES.index((p, g))] for p, g, w in GRID])


def all_days(ahead, share, case, h):
    return np.array([[(x > q).sum(1) for q in h] for x in (rain_case(ahead, share, case, p, g, 100.0)[0] for p, g in MOVES)])


def one_gauge(job):
    """For every winter that falls in a case: the error of each setting (choosing) or of the chosen ones and the rivals (testing)."""
    row, r, chosen = job
    a, first = tables.winters(row)
    a = a[: 2026 - first]
    rain, rain_first = tables.rain(r["region"])
    assert rain_first == first and len(rain) == len(a)
    ok = np.isfinite(a).all(1)
    h = np.log([r[q] for q in LEVELS])
    out = []
    years = range(first, TRAIN_TO + 1) if chosen is None else TEST
    for name, day in DATES.items():
        if chosen is None and name == "1 March":
            continue  # not used to choose anything
        n = SEASON_LAST - day
        for year in years:
            t = year - first
            if not ok[t]:
                continue
            before = np.arange(len(a)) < t if chosen is not None else (np.arange(len(a)) != t) & (np.arange(len(a)) <= TRAIN_TO - first)
            fell = rain[:, day + 1 : SEASON_LAST + 1].sum(1)
            real = fell[t] / fell[before].mean()
            case = case_of(real) or (0.6 if chosen is not None and real < 0.5 else None)  # under half is scored apart, against us
            if case is None:
                if chosen is not None:
                    out.append((row, year, name, None, real, "", np.nan) + (np.nan,) * 10 + (None,))
                continue
            use = before & ok
            share = fell[use] / fell[before].mean()
            past, now = a[use], state(a[t], day)
            ahead, truth = replay(past, now, day, r["keep"], r["fade"]), (a[t, day + 1 : SEASON_LAST + 1][None, :] > h[:, None]).sum(1)
            same = np.ones(len(past))
            if chosen is None:
                loss = scores(all_days(ahead, share, case, h), truth, share, case)
                plain = [sum(score(np.minimum((ahead > q).sum(1) * case**z, n), same, y) for q, y in zip(h, truth)) for z in POWER]
                out.append((loss.sum(1), np.array(plain), case))
                continue
            p, g, w, z = chosen
            x, u = rain_case(ahead, share, case, p, g, w)
            x0, _ = rain_case(past[:, day + 1 :], share, case, p, g, w)
            every = scores(all_days(ahead, share, case, h), truth, share, case).astype(np.float32)
            for j, (lev, q, y) in enumerate(zip(LEVELS, h, truth)):
                mine, base, usual, dry = (x > q).sum(1), (ahead > q).sum(1), (past[:, day + 1 :] > q).sum(1), (x0 > q).sum(1)
                lo, mid, hi = weighted_quantile(mine, u, [0.1, 0.5, 0.9])
                blo, bhi = np.quantile(base, [0.1, 0.9])
                out.append((row, year, name, case, real, lev, y, score(mine, u, y), score(base, same, y), score(usual, same, y), score(usual * case, same, y), score(base * case, same, y),
                            score(base * case**z, same, y), score(dry, u, y), float(lo - 0.5 <= y <= hi + 0.5), float(blo - 0.5 <= y <= bhi + 0.5), mid - y, every[:, j]))
    if chosen is None:
        return sum(x[0] for x in out), sum(x[1] for x in out), len(out)
    return out


COLUMNS = "row winter date case real level truth cases_method outlook usual usual_times_share outlook_times_share outlook_times_tuned_share rain_only inside outlook_inside miss every".split()
RIVALS = COLUMNS[8:14]


@lru_cache(maxsize=None)
def draws(n):
    """Every way to draw n winters out of n with replacement: how often each one is drawn, and the chance of it. Above ten winters, 20,000 random draws."""
    if n > 10:
        return np.random.default_rng(20261228).multinomial(n, np.full(n, 1 / n), 20000), np.full(20000, 1 / 20000)
    bars = np.array(list(combinations(range(2 * n - 1), n - 1)), int).reshape(-1, n - 1)
    edge = np.c_[np.full(len(bars), -1), bars, np.full(len(bars), 2 * n - 1)]
    k = np.diff(edge, axis=1) - 1
    fact = np.array([factorial(i) for i in range(n + 1)], float)
    return k, fact[n] / fact[k].prod(1) / float(n) ** n


def gain_range(a, b):
    """The middle 95% of the gain when winters are drawn again, over every possible draw, so no random numbers are needed. One winter has no range."""
    if len(a) < 2:
        return None
    k, chance = draws(len(a))
    x = 1 - (k @ a) / (k @ b)
    o = np.argsort(x, kind="stable")
    at = np.cumsum(chance[o])
    return [round(float(x[o][min(np.searchsorted(at, q), len(x) - 1)]), 3) for q in (0.025, 0.975)]


def nearby(k, chosen):
    """The gain with the settings next to the chosen ones (one step in pull or width, the other lag), changed for all three kinds of river at once."""
    e = np.stack(k.every)
    w = k.winter.to_numpy()
    b = pd.Series(k.outlook.to_numpy(float)).groupby(w).sum().to_numpy()
    out = {}
    for name, dp, dw, turn in (("less pull", -1, 0, False), ("more pull", 1, 0, False), ("wider", 0, 1, False), ("other lag", 0, 0, True)):
        mine = np.empty(len(k))
        for s, (p, lag, width) in chosen.items():
            pull = PULL[min(max(PULL.index(p) + dp, 0), len(PULL) - 1)]
            t = LAG[1 - LAG.index(lag)] if turn else lag
            pick = GRID.index((pull, t if pull else LAG[0], WIDTH[min(WIDTH.index(width) + dw, len(WIDTH) - 1)]))
            m = (k.speed == s).to_numpy()
            mine[m] = e[m, pick]
        a = pd.Series(mine).groupby(w).sum().to_numpy()
        out[name] = {"better_by": round(float(1 - a.sum() / b.sum()), 3), "range": gain_range(a, b)}
    return out


def gain(c, against="outlook"):
    """Mean errors and the share by which the method is better, with a range from drawing the winters again."""
    s = c.groupby("winter")[["cases_method", against]].agg("sum")
    return {"winters": len(s), "winters_better": int((s.cases_method < s[against]).sum()), "cases": len(c), "method": round(float(c.cases_method.mean()), 2), against: round(float(c[against].mean()), 2),
            "better_by": round(float(1 - s.cases_method.sum() / s[against].sum()), 3), "range": gain_range(s.cases_method.to_numpy(), s[against].to_numpy())}


def full(c):
    return {**gain(c), "rivals": {k: round(float(c[k].mean()), 2) for k in RIVALS}, "better_than_tuned_rule": gain(c, "outlook_times_tuned_share")["better_by"],
            "better_than_tuned_rule_range": gain(c, "outlook_times_tuned_share")["range"], "likely_range_holds": round(float(c.inside.mean()), 3),
            "outlook_range_holds": round(float(c.outlook_inside.mean()), 3), "middle_too_high_by": round(float(c.miss.mean()), 1)}


def verdict(res):
    """May this case be shown in this region? The last condition was added after the first results; it can only take cases away."""
    if res["winters"] < MIN_WINTERS:
        return "few winters"
    if res["range"][0] <= 0:
        return "not better"
    return "yes" if min(v["range"][0] for v in res["nearby_settings"].values()) > 0 else "not steady"


def work(g, speed):
    """The slow part: choose the settings, then score the test winters."""
    rec = [r[[*LEVELS, "keep", "fade", "region"]].to_dict() for _, r in g.iterrows()]
    with ProcessPoolExecutor(4) as pool:
        got = []
        for i, x in enumerate(pool.map(one_gauge, [(i, r, None) for i, r in enumerate(rec)], chunksize=8), 1):
            got.append(x)
            if i % 100 == 0:
                print(f"choosing: {i} of {len(g)} gauges", flush=True)
        loss, plain = np.array([x[0] for x in got]), np.array([x[1] for x in got])
        chosen, power = {}, {}
        base = GRID.index((0.0, LAG[0], 100.0))  # this is the present outlook
        for s in ("slow", "middle", "fast"):
            m = speed == s
            chosen[s], power[s] = GRID[loss[m].sum(0).argmin()], POWER[plain[m].sum(0).argmin()]
            best = loss[m].sum(0) / loss[m].sum(0)[base]
            print(s, "chosen", chosen[s], f"{1 - best.min():.1%} better on the older winters; rain weights only", f"{1 - min(best[i] for i, k in enumerate(GRID) if k[0] == 0):.1%}",
                  "move only", f"{1 - min(best[i] for i, k in enumerate(GRID) if k[2] == 100.0):.1%}", "tuned rule", power[s], f"{1 - (plain[m].sum(0) / loss[m].sum(0)[base]).min():.1%}", flush=True)
        # only now are the test winters opened
        rows = [k for x in pool.map(one_gauge, [(i, r, (*chosen[s], power[s])) for i, (r, s) in enumerate(zip(rec, speed))], chunksize=8) for k in x]
    return pd.DataFrame(rows, columns=COLUMNS), chosen, power


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--keep", type=Path, help="keep the scores of every case in this file, or use them if the file is there: only the tables are worked out again")
    keep_file = ap.parse_args().keep
    g = tables.gauges().reset_index(drop=True).merge(tables.regions().reset_index(), on="id", how="left", validate="one_to_one")
    speed = np.where(g.kind < 3, "slow", np.where(g.kind > 6, "fast", "middle"))
    if keep_file and keep_file.exists():
        c, chosen, power = pd.read_pickle(keep_file)
    else:
        start = time.time()
        c, chosen, power = work(g, speed)
        print(f"{time.time() - start:.0f} seconds", flush=True)
        if keep_file:
            pd.to_pickle((c, chosen, power), keep_file)
    c["region"], c["speed"] = g.region.to_numpy()[c.row], speed[c.row]
    late = c.date == "1 March"
    all_times = c.drop_duplicates(["region", "winter", "date"])
    fell = all_times[all_times.date != "1 March"]
    out_of = {"region_winter_dates": len(fell), "under_50": int((fell.real < 0.5).sum()), "over_110": int((fell.real >= 1.1).sum())}
    c = c[c.case.notna()].copy()
    c["case"] = c.case.astype(float)
    c["low"] = c.real < 0.5
    main_, march = c[~late.reindex(c.index) & ~c.low], c[late.reindex(c.index) & ~c.low]
    lab = lambda x: f"{x:.0%}".rstrip("%")  # noqa: E731
    show, regions = {}, {}
    for reg in FULL:
        regions[reg] = {}
        for x in CASES:
            k = main_[(main_.region == reg) & (main_.case == x)]
            res = full(k) if len(k) else {"winters": 0}
            if len(k):
                res["winters_by_date"] = {d: int(k[k.date == d].winter.nunique()) for d in list(DATES)[:4]}
                res["nearby_settings"] = nearby(k, chosen)
                res["which"] = sorted(int(y) for y in k.winter.unique())
            regions[reg][lab(x)] = res
            show.setdefault(reg, {})[lab(x)] = verdict(res)
    out = {
        "settings": {s: {"pull": k[0], "lag": k[1], "width": k[2], "rule_power": power[s]} for s, k in chosen.items()},
        "not_in_a_case": out_of, "all": full(main_), "england": {lab(x): full(main_[main_.case == x]) for x in CASES},
        "under_70_with_the_driest": full(c[~late.reindex(c.index) & (c.case == 0.6)]),
        "by_speed": {s: {lab(x): full(main_[(main_.speed == s) & (main_.case == x)]) for x in CASES} for s in ("slow", "middle", "fast")},
        "by_region": regions, "by_date": {d: full(main_[main_.date == d]) for d in list(DATES)[:4]}, "march": full(march), "show": show,
    }
    m = json.loads((ROOT / "results/metrics.json").read_text())
    m["rain_cases"] = out
    (ROOT / "results/metrics.json").write_text(json.dumps(m, indent=1))
    keep = {"settings": out["settings"], "show": show, "march": out["march"]["range"][0] > 0, "names": NAMES,
            "tests": {r: {x: {"winters": v["winters"], **{k: round(v[k], 1) for k in ("method", "outlook") if k in v}} for x, v in d.items()} for r, d in regions.items()}}
    (ROOT / "data/rain_tests.json").write_text(json.dumps(keep, indent=1))
    brief = lambda v: f"{v['winters']} winters ({v['winters_better']} better), {v['method']} against {v['outlook']}: {v['better_by']:.0%} {v['range']}; holds {v['likely_range_holds']:.0%} (outlook {v['outlook_range_holds']:.0%}); high by {v['middle_too_high_by']}; {v['rivals']}; than tuned rule {v['better_than_tuned_rule']:.0%} {v['better_than_tuned_rule_range']}" if "method" in v else str(v)  # noqa: E731
    print(json.dumps(out["settings"]), out_of)
    for k, v in [("all", out["all"]), *out["england"].items(), ("under 70", out["under_70_with_the_driest"]), ("march", out["march"]), *out["by_date"].items(),
                 *[(f"{s} {x}", v) for s, d in out["by_speed"].items() for x, v in d.items()], *[(f"{r} {x} {show[r][x]} {v.get('which')} {v.get('winters_by_date')}", v) for r, d in regions.items() for x, v in d.items()]]:
        print(k, "|", brief(v), "| nearby", {a: (b["better_by"], b["range"]) for a, b in v.get("nearby_settings", {}).items()})


if __name__ == "__main__":
    main()
