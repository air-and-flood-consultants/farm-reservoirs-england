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
KINDS = ("slow", "middle", "fast")
NEAR = ("less pull", "more pull", "wider", "other lag")


def next_to(p, lag, width):
    """The settings one step from the chosen ones, in the order of NEAR."""
    out = []
    for dp, dw, turn in ((-1, 0, False), (1, 0, False), (0, 1, False), (0, 0, True)):
        pull = PULL[min(max(PULL.index(p) + dp, 0), len(PULL) - 1)]
        t = LAG[1 - LAG.index(lag)] if turn else lag
        out.append((pull, t if pull else LAG[0], WIDTH[min(WIDTH.index(width) + dw, len(WIDTH) - 1)]))
    return out


def off(x, w, y):
    """How far the middle number, rounded as the tool prints it, was from the real number of days. This is the "days from what happened" of the sentences."""
    return abs(int(weighted_quantile(x, w, 0.5) + 0.5) - int(y))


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
                    out.append((row, year, name, None, real, "", np.nan) + (np.nan,) * 14 + (None, None))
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
            close = [rain_case(ahead, share, case, *s) for s in next_to(p, g, w)]
            every = scores(all_days(ahead, share, case, h), truth, share, case).astype(np.float32)
            for j, (lev, q, y) in enumerate(zip(LEVELS, h, truth)):
                mine, base, usual, dry = (x > q).sum(1), (ahead > q).sum(1), (past[:, day + 1 :] > q).sum(1), (x0 > q).sum(1)
                lo, mid, hi = weighted_quantile(mine, u, [0.1, 0.5, 0.9])
                blo, bhi = np.quantile(base, [0.1, 0.9])
                out.append((row, year, name, case, real, lev, y, score(mine, u, y), score(base, same, y), score(usual, same, y), score(usual * case, same, y), score(base * case, same, y),
                            score(base * case**z, same, y), score(dry, u, y), float(lo - 0.5 <= y <= hi + 0.5), float(blo - 0.5 <= y <= bhi + 0.5), mid - y,
                            off(mine, u, y), off(base, same, y), off(usual * case, same, y), off(base * case**z, same, y), every[:, j], [off((k > q).sum(1), v, y) for k, v in close]))
    if chosen is None:
        return sum(x[0] for x in out), sum(x[1] for x in out), len(out)
    return out


COLUMNS = "row winter date case real level truth cases_method outlook usual usual_times_share outlook_times_share outlook_times_tuned_share rain_only inside outlook_inside miss off outlook_off usual_times_share_off tuned_share_off every near_off".split()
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
    mine, other = k @ np.asarray(a, float), k @ np.asarray(b, float)
    x = 1 - np.divide(mine, other, out=np.where(mine > 0, np.inf, 1.0), where=other > 0)  # nothing to gain in a draw where the outlook had no error at all
    o = np.argsort(x, kind="stable")
    at = np.cumsum(chance[o])
    return [round(float(x[o][min(np.searchsorted(at, q), len(x) - 1)]), 3) for q in (0.025, 0.975)]


def by_winter(k, *columns):
    return [k.groupby("winter")[c].sum().to_numpy(float) for c in columns]


def nearby(k, chosen):
    """The gain with the settings next to the chosen ones, changed for all three kinds of river at once: in the score of the whole spread and in the miss of the middle number."""
    every, near_off = np.stack(k.every), np.stack(k.near_off)
    pick = {s: [GRID.index(x) for x in next_to(*chosen[s])] for s in chosen}
    at = np.array([pick[s] for s in k.speed])
    out = {}
    for i, name in enumerate(NEAR):
        a, b, c, d = by_winter(k.assign(a=every[np.arange(len(k)), at[:, i]], c=near_off[:, i]), "a", "outlook", "c", "outlook_off")
        out[name] = {"better_by": round(float(1 - a.sum() / b.sum()), 3), "range": gain_range(a, b), "off_better_by": round(float(1 - c.sum() / d.sum()), 3), "off_range": gain_range(c, d)}
    return out


def middle(c, against="outlook_off"):
    """How far the middle number was from what happened, in days, against the outlook's middle number."""
    a, b = by_winter(c, "off", against)
    return {"line": round(float(c.off.mean()), 1), "outlook": round(float(c[against].mean()), 1), "winters": len(a), "winters_better": int((a < b).sum()),
            "better_by": round(float(1 - a.sum() / b.sum()), 3) if b.sum() else 0.0, "range": gain_range(a, b)}


def gain(c, against="outlook"):
    """Mean errors and the share by which the method is better, with a range from drawing the winters again."""
    s = c.groupby("winter")[["cases_method", against]].agg("sum")
    return {"winters": len(s), "winters_better": int((s.cases_method < s[against]).sum()), "cases": len(c), "method": round(float(c.cases_method.mean()), 2), against: round(float(c[against].mean()), 2),
            "better_by": round(float(1 - s.cases_method.sum() / s[against].sum()), 3), "range": gain_range(s.cases_method.to_numpy(), s[against].to_numpy())}


def full(c):
    return {**gain(c), "middle_number": middle(c), "middle_number_rivals": {k: round(float(c[k].mean()), 1) for k in ("usual_times_share_off", "tuned_share_off")},
            "middle_number_than_tuned_rule": middle(c, "tuned_share_off")["better_by"], "rivals": {k: round(float(c[k].mean()), 2) for k in RIVALS}, "better_than_tuned_rule": gain(c, "outlook_times_tuned_share")["better_by"],
            "better_than_tuned_rule_range": gain(c, "outlook_times_tuned_share")["range"], "likely_range_holds": round(float(c.inside.mean()), 3),
            "outlook_range_holds": round(float(c.outlook_inside.mean()), 3), "middle_too_high_by": round(float(c.miss.mean()), 1)}


def passes(k):
    """At least three winters, and clearly closer than the outlook both in the miss of the middle number and in the score of the whole spread."""
    if k.winter.nunique() < MIN_WINTERS:
        return "few winters"
    a, b, c, d = by_winter(k, "cases_method", "outlook", "off", "outlook_off")
    return "yes" if gain_range(a, b)[0] > 0 and gain_range(c, d)[0] > 0 else "not better"


def verdicts(k, near):
    """May this case be shown in this region? One answer for each date, flow and kind of river: "yes", or the first reason why not.

    A line has to pass in every group the question falls in: the region, the kind of river, the date, the flow, and date and flow together. The small groups
    alone would not do: with three winters a pass only means that all three were better, which luck does one time in eight. All but the region was added
    after the first results; it can only take lines away.
    """
    whole = passes(k)
    if whole == "yes" and min(min(v["range"][0], v["off_range"][0]) for v in near.values()) <= 0:
        whole = "not steady"
    kind = {s: passes(k[k.speed == s]) for s in KINDS}
    flow = {q: passes(k[k.level == q]) for q in LEVELS}
    out, alone, date = {}, {}, {}
    for d in list(DATES)[:4]:
        now = k[k.date == d]
        date[d], out[d], alone[d] = passes(now), {}, {}
        for q in LEVELS:
            alone[d][q] = passes(now[now.level == q])
            out[d][q] = {}
            for s in KINDS:
                steps = [("few winters", whole == "few winters"), ("few on this date", date[d] == "few winters"), ("not better", whole == "not better"), ("not steady", whole == "not steady"),
                         ("not on this kind", kind[s] != "yes"), ("not on this date", date[d] != "yes"), ("not at this flow", flow[q] != "yes"), ("not at this date and flow", alone[d][q] != "yes")]
                out[d][q][s] = next((name for name, stop in steps if stop), "yes")
    return {"whole": whole, "by_kind": kind, "by_date": date, "by_flow": flow, "alone": alone, "show": out}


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
        for s in KINDS:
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
    show, regions, passed, brief_tests = {}, {}, {}, {}
    four = list(DATES)[:4]
    two = lambda z: {"score": gain(z), "middle_number": middle(z)} if len(z) else {"winters": 0}  # noqa: E731
    for reg in FULL:
        regions[reg], passed[reg], show[reg], brief_tests[reg] = {}, {}, {}, {}
        for x in CASES:
            k = main_[(main_.region == reg) & (main_.case == x)]
            res = full(k)
            res["winters_by_date"] = {d: int(k[k.date == d].winter.nunique()) for d in four}
            res["nearby_settings"] = nearby(k, chosen)
            res["which"] = sorted(int(y) for y in k.winter.unique())
            res["by_date"] = {d: two(k[k.date == d]) for d in four}
            res["by_flow"] = {q: two(k[k.level == q]) for q in LEVELS}
            res["by_kind"] = {s: two(k[k.speed == s]) for s in KINDS}
            res["by_date_and_flow"] = {d: {q: two(k[(k.date == d) & (k.level == q)]) for q in LEVELS} for d in four}
            res["by_date_flow_and_kind"] = {d: {q: {s: two(k[(k.date == d) & (k.level == q) & (k.speed == s)]) for s in KINDS} for q in LEVELS} for d in four}  # what a line quotes
            v = verdicts(k, res["nearby_settings"])
            regions[reg][lab(x)], show[reg][lab(x)] = res, v.pop("show")
            passed[reg][lab(x)] = v
            brief_tests[reg][lab(x)] = {"winters": res["winters"], "whole": v["whole"], "winters_by_date": res["winters_by_date"], "middle_number": [res["middle_number"]["line"], res["middle_number"]["outlook"]],
                                        "quoted": {d: {q: {s: [z["middle_number"][n] for n in ("line", "outlook", "winters")] for s, z in e.items() if "middle_number" in z} for q, e in f.items()} for d, f in res["by_date_flow_and_kind"].items()}}
    each = [(r, x, d, q) for r in FULL for x in show[r] for d in four for q in LEVELS]
    alone = [passed[r][x]["alone"][d][q] for r, x, d, q in each]
    count = {"lines": len(FULL) * len(CASES), "lines_that_pass_in_their_region": sum(v["whole"] == "yes" for d in passed.values() for v in d.values()), "groups": len(each),
             "groups_with_three_winters": sum(a != "few winters" for a in alone), "groups_that_pass_alone": alone.count("yes"), "groups_shown_for_some_river": sum("yes" in show[r][x][d][q].values() for r, x, d, q in each)}
    out = {
        "settings": {s: {"pull": k[0], "lag": k[1], "width": k[2], "rule_power": power[s]} for s, k in chosen.items()},
        "not_in_a_case": out_of, "all": full(main_), "england": {lab(x): full(main_[main_.case == x]) for x in CASES},
        "under_70_with_the_driest": full(c[~late.reindex(c.index) & (c.case == 0.6)]),
        "by_speed": {s: {lab(x): full(main_[(main_.speed == s) & (main_.case == x)]) for x in CASES} for s in KINDS},
        "by_region": regions, "by_date": {d: full(main_[main_.date == d]) for d in list(DATES)[:4]}, "march": full(march), "count": count, "passed": passed, "show": show,
    }
    m = json.loads((ROOT / "results/metrics.json").read_text())
    m["rain_cases"] = out
    (ROOT / "results/metrics.json").write_text(json.dumps(m, indent=1))
    keep = {"settings": out["settings"], "names": NAMES, "dates": {d: DATES[d] for d in four}, "flows": LEVELS, "tests": brief_tests, "show": show}
    (ROOT / "data/rain_tests.json").write_text(json.dumps(keep, indent=1))
    brief = lambda v: f"{v['winters']} winters ({v['winters_better']} better), {v['method']} against {v['outlook']}: {v['better_by']:.0%} {v['range']}; holds {v['likely_range_holds']:.0%} (outlook {v['outlook_range_holds']:.0%}); high by {v['middle_too_high_by']}; MIDDLE {v['middle_number']} {v['middle_number_rivals']} {v['middle_number_than_tuned_rule']}; {v['rivals']}; than tuned rule {v['better_than_tuned_rule']:.0%} {v['better_than_tuned_rule_range']}" if "method" in v else str(v)  # noqa: E731
    print(json.dumps(out["settings"]), out_of)
    for k, v in [("all", out["all"]), *out["england"].items(), ("under 70", out["under_70_with_the_driest"]), ("march", out["march"]), *out["by_date"].items(),
                 *[(f"{s} {x}", v) for s, d in out["by_speed"].items() for x, v in d.items()], *[(f"{r} {x} {passed[r][x]['whole']} {v.get('which')} {v.get('winters_by_date')}", v) for r, d in regions.items() for x, v in d.items()]]:
        print(k, "|", brief(v), "| nearby", {a: tuple(b.values()) for a, b in v.get("nearby_settings", {}).items()})
    for r, d in regions.items():
        for x, v in d.items():
            if passed[r][x]["whole"] in ("yes", "not steady"):
                print(r, x, passed[r][x])
                for a, b in [*v["by_kind"].items(), *v["by_date"].items(), *v["by_flow"].items(), *[(f"{d_} {q}", z) for d_, f in v["by_date_and_flow"].items() for q, z in f.items()]]:
                    print("  ", a, b.get("middle_number"), "score", b.get("score", {}).get("better_by"), b.get("score", {}).get("range"))
    print(count)


if __name__ == "__main__":
    main()
