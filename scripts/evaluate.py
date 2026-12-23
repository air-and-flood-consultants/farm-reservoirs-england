"""Choose the settings on winters up to 2013/14, then score the last twelve winters. Writes data/settings.csv and results/metrics.json.

    python scripts/evaluate.py
"""

from __future__ import annotations

import json
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from farm_reservoirs.model import FADE, KEEP, SEASON_LAST, state  # noqa: E402
from farm_reservoirs.tables import winters  # noqa: E402

warnings.filterwarnings("ignore", "Mean of empty slice|All-NaN")
TRAIN_TO = 2013  # the last winter used to choose settings starts in this year
TEST = range(2014, 2026)
DATES = {"1 November": 32, "1 December": 62, "1 January": 93, "1 February": 124}
LEVELS = ("q20", "q30", "q50", "q70")
GRID = [(0.0, 5)] + [(k, f) for k in KEEP[1:] for f in FADE]
RNG = np.random.default_rng(20261223)


def crps_rows(x, y, valid):
    """CRPS of each row of outcomes ``x`` (cases, members) for the truth ``y``, using only ``valid`` members."""
    x = np.where(valid, x, np.nan)
    s = np.sort(x, axis=1)
    m = valid.sum(1)
    i = np.arange(1, x.shape[1] + 1)[None, :]
    spread = 2 * np.nansum((2 * i - m[:, None] - 1) * s, axis=1) / (m * (m - 1))
    return np.nanmean(np.abs(x - y[:, None]), axis=1) - 0.5 * spread


def days_above(a, day, levels, targets, sources_before):
    """For each target winter, setting and level: the number of days above the level in every other (or every earlier) winter, replayed."""
    ahead = a[:, day + 1 : SEASON_LAST + 1]
    s = state(a, day)
    ok = np.isfinite(a).all(1)
    k = np.arange(1, ahead.shape[1] + 1)
    out = {}
    for keep, fade in GRID:
        w = keep * np.exp(-k / fade)
        x = np.empty((len(targets), len(levels), len(a)), np.float32)
        for j, t in enumerate(targets):
            moved = ahead + w[None, :] * (s[t] - s)[:, None]
            for q, h in enumerate(levels):
                x[j, q] = (moved > h).sum(1)
        out[keep, fade] = x
    valid = np.zeros((len(targets), len(a)), bool)
    for j, t in enumerate(targets):
        valid[j] = ok & ((np.arange(len(a)) < t) if sources_before else (np.arange(len(a)) != t))
    truth = np.array([[(ahead[t] > h).sum() for h in levels] for t in targets], float)
    return out, truth, valid, s


def one_gauge(job):
    """Training loss of every setting for one gauge, how fast its flow changes, and its test cases."""
    row, r = job
    a, first = winters(row)
    a = a[: 2026 - first]  # the running winter is never used here
    levels = np.log([r[q] for q in LEVELS])
    ok = np.isfinite(a).all(1)
    train = [i for i in range(TRAIN_TO - first + 1) if ok[i]]
    test = [y - first for y in TEST if ok[y - first]]
    loss, cases, b = np.zeros(len(GRID)), [], a[: TRAIN_TO - first + 1]
    for name, day in DATES.items():
        x, y, valid, _ = days_above(b, day, levels, train, False)
        for i, s in enumerate(GRID):
            loss[i] += sum(crps_rows(x[s][:, q], y[:, q], valid).mean() for q in range(len(levels)))
        x, y, valid, st = days_above(a, day, levels, test, True)
        n = SEASON_LAST - day
        for j, t in enumerate(test):
            rank = float((st[:t][ok[:t]] < st[t]).mean())
            for q, h in enumerate(levels):
                e = np.array([crps_rows(x[s][j : j + 1, q], y[j : j + 1, q], valid[j : j + 1])[0] for s in GRID], np.float32)
                p = np.array([(x[s][j, q][valid[j]] >= n / 2).mean() for s in GRID], np.float32)
                lohi = np.array([np.quantile(x[s][j, q][valid[j]], (0.1, 0.9)) for s in GRID], np.float32)
                now = float(a[t, day] > h) * n
                cases.append((row, first + t, name, LEVELS[q], n, y[j, q], rank, abs(now - y[j, q]), e, p, lohi))
    return loss, float(np.nanmean(np.abs(np.diff(a[train], axis=1)))), cases


def main():
    g = pd.read_csv(ROOT / "data/gauges.csv")
    with ProcessPoolExecutor(4) as pool:
        got = list(pool.map(one_gauge, [(i, r[list(LEVELS)].to_dict()) for i, (_, r) in enumerate(g.iterrows())], chunksize=8))
    train_loss, flash = np.array([x[0] for x in got]), np.array([x[1] for x in got])
    cases = [k for x in got for k in x[2]]
    c = pd.DataFrame(cases, columns="row winter date level days truth rank today e p lohi".split())
    E, P, Q = np.stack(c.e), np.stack(c.p), np.stack(c.lohi)
    c = c.drop(columns=["e", "p", "lohi"])

    # settings: each river's own, or those of rivers of the same kind (tenths by how fast they change); decided on the training winters
    kind = pd.qcut(flash, 10, labels=False)
    own = train_loss.argmin(1)
    fold = RNG.permutation(len(g)) % 5
    shared = np.zeros(len(g), int)
    for i in range(len(g)):
        same = (kind == kind[i]) & (fold != fold[i])
        shared[i] = (train_loss[same] / train_loss[same][:, :1]).mean(0).argmin()
    rows_ = c.row.to_numpy()
    score = {"usual": E[:, 0], "model": E[np.arange(len(c)), shared[rows_]], "own": E[np.arange(len(c)), own[rows_]], "today": c.today.to_numpy()}
    brier = {k: (P[np.arange(len(c)), v] - (c.truth >= c.days / 2)) ** 2 for k, v in {"usual": np.zeros(len(c), int), "model": shared[rows_]}.items()}

    def gain(mask, a="model", b="usual", what=score):
        """Mean scores and the share by which ``a`` is better than ``b``, with a range from resampling winters."""
        m = np.asarray(mask)
        w = c.winter.to_numpy()[m]
        sa, sb = pd.Series(np.asarray(what[a])[m]).groupby(w).agg(["sum", "size"]), pd.Series(np.asarray(what[b])[m]).groupby(w).agg(["sum", "size"])
        pick = RNG.integers(0, len(sa), (4000, len(sa)))
        g_ = 1 - sa["sum"].to_numpy()[pick].sum(1) / sb["sum"].to_numpy()[pick].sum(1)
        return {"cases": int(m.sum()), a: round(float(sa["sum"].sum() / sa["size"].sum()), 4), b: round(float(sb["sum"].sum() / sb["size"].sum()), 4), "better_by": round(float(1 - sa["sum"].sum() / sb["sum"].sum()), 3), "range": [round(float(v), 3) for v in np.quantile(g_, [0.025, 0.975])]}

    all_ = np.ones(len(c), bool)
    mine = np.arange(len(c)), shared[rows_]
    inside = (c.truth >= Q[mine][:, 0] - 0.5) & (c.truth <= Q[mine][:, 1] + 0.5)
    said, half = P[mine], (c.truth >= c.days / 2).to_numpy()
    dry = (c["rank"] <= 1 / 3).to_numpy()
    very = (c["rank"] <= 0.1).to_numpy()
    below, above = (c.truth < Q[mine][:, 0] - 0.5).to_numpy(), (c.truth > Q[mine][:, 1] + 0.5).to_numpy()
    lat, lon = g.lat.to_numpy()[rows_], g.lon.to_numpy()[rows_]
    east = (lat > 51.5) & (lat < 53.6) & (lon > -0.6)
    res = {
        "gauges": len(g), "test_winters": [min(TEST), max(TEST)], "cases": len(c),
        "all": gain(all_), "against_today": gain(all_, b="today"), "own_settings": gain(all_, a="own"),
        "dry_start": gain(dry), "east": gain(east), "east_dry_start": gain(east & dry), "very_dry_start": gain(very), "east_very_dry_start": gain(east & very),
        "by_date": {d: gain((c.date == d).to_numpy()) for d in DATES}, "by_level": {q: gain((c.level == q).to_numpy()) for q in LEVELS},
        "slow_rivers": gain(kind[rows_] < 3), "middle_rivers": gain((kind[rows_] >= 3) & (kind[rows_] < 7)), "fast_rivers": gain(kind[rows_] >= 7),
        "half_the_days_brier": gain(all_, what=brier), "half_the_days_brier_dry_start": gain(dry, what=brier),
        "likely_range": {k: {"holds": round(float(inside[v].mean()), 3), "fewer_days_than_it": round(float(below[v].mean()), 3), "more_days_than_it": round(float(above[v].mean()), 3)}
                         for k, v in {"all": all_, "dry_start": dry, "very_dry_start": very}.items()},
        "chance_said_and_seen": [{"said": [lo, hi], "cases": int(((said >= lo) & (said < hi + 1e-9)).sum()), "mean_said": round(float(said[(said >= lo) & (said < hi + 1e-9)].mean()), 2),
                                  "seen": round(float(half[(said >= lo) & (said < hi + 1e-9)].mean()), 2)} for lo, hi in ((0, 0.199), (0.2, 0.399), (0.4, 0.599), (0.6, 0.799), (0.8, 1))],
        "by_winter": {int(y): gain((c.winter == y).to_numpy())["better_by"] for y in TEST},
        "east_dry_start_by_winter": {int(y): gain((c.winter == y).to_numpy() & east & dry)["better_by"] for y in TEST if ((c.winter == y).to_numpy() & east & dry).any()},
    }
    (ROOT / "results/metrics.json").write_text(json.dumps(res, indent=1))
    (ROOT / "data/tests.json").write_text(json.dumps({k: res[k] for k in ("all", "dry_start", "very_dry_start", "slow_rivers", "middle_rivers", "fast_rivers", "likely_range", "chance_said_and_seen")}))
    pd.DataFrame({"id": g.id, "keep": [GRID[i][0] for i in shared], "fade": [GRID[i][1] for i in shared], "kind": kind}).to_csv(ROOT / "data/settings.csv", index=False)
    print(json.dumps(res, indent=1))
    print(pd.Series([GRID[i] for i in shared]).groupby(kind).agg(lambda s: s.mode()[0]).to_string())


if __name__ == "__main__":
    main()
