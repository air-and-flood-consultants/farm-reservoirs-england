"""Give each gauge its Met Office rain region and keep the daily rain of every past winter.

    python scripts/build_rain.py --raw <folder>

data/regions.csv  each gauge's rain region, and how far it is from the nearest line between two regions
data/rain.npz     daily rain from 30 September to 31 March for each region and winter, in hundredths of a millimetre
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
FIRST, LAST = 1990, 2025  # winters by the year they start in; only complete ones
REGIONS = {"SEEP": "south east", "SWEP": "south west", "CEP": "central", "NWEP": "north west", "NEEP": "north east"}

# The Met Office publishes the regions only as a small picture, ewp_regions.gif. These are places on its coast, as picture points and as
# British National Grid metres, that tie the picture to the map.
TIES = {
    "North Foreland": (293.5, 395, 640000, 170000), "Lowestoft": (299, 340, 655500, 293700), "Beachy Head": (260, 427, 559000, 95000),
    "Portland Bill": (178, 436, 367700, 68300), "Flamborough Head": (244, 272, 525500, 470600), "Spurn Head": (253, 295, 540000, 411000),
    "mouth of the Tees": (215, 250, 455000, 528000), "Carmel Head": (120, 297, 229000, 393000), "St Bees Head": (145, 252, 294000, 514500),
}
# The dotted lines of the picture, in picture points. Three of them meet at B (north of Stoke-on-Trent), three at A (mid Wales) and three at C (near Cheltenham).
A, B, C = (159, 333), (199, 317), (190, 376)
LINES = {
    ("NWEP", "NEEP"): [(170, 190), (178, 210), (181, 223), (187, 240), (193, 262), (196, 280), (198, 295), B],
    ("NEEP", "CEP"): [B, (210, 311), (221, 302), (232, 293), (240, 283), (244, 277), (250, 271)],
    ("NWEP", "CEP"): [B, (190, 321), (178, 327), A],
    ("NWEP", "SWEP"): [A, (140, 336), (120, 338)],
    ("SWEP", "CEP"): [A, (165, 345), (172, 356), (181, 367), C],
    ("SEEP", "CEP"): [C, (200, 369), (210, 365), (219, 364), (232, 366), (245, 369), (258, 371), (290, 372)],
    ("SWEP", "SEEP"): [C, (196, 382), (202, 389), (203, 398), (201, 409), (197, 423), (195, 437)],
}


def picture_to_grid():
    """Least squares fit from picture points to metres, and the size of the misses at the tie points."""
    t = np.array(list(TIES.values()), float)
    m = np.c_[t[:, :2], np.ones(len(t))]
    k, *_ = np.linalg.lstsq(m, t[:, 2:], rcond=None)
    return k, np.hypot(*(m @ k - t[:, 2:]).T)


def rain(raw):
    out = np.zeros((len(REGIONS), LAST - FIRST + 1, 183), np.uint16)
    for i, code in enumerate(REGIONS):
        got = re.findall(r"^(\d{4}-\d\d-\d\d)\s+(-?[\d.]+)\s*$", (raw / f"Had{code}_daily_totals.txt").read_text(), re.M)
        d = pd.Series([float(v) for _, v in got], pd.to_datetime([t for t, _ in got], format="%Y-%m-%d"))
        assert d.index.is_unique
        got = re.findall(r"^\s*(\d{4})((?:\s+-?[\d.]+){13})\s*$", (raw / f"Had{code}_monthly_totals.txt").read_text(), re.M)
        monthly = pd.DataFrame([[float(v) for v in x.split()] for _, x in got], [int(y) for y, _ in got], range(1, 14))
        apart = []
        for y in range(FIRST, LAST + 1):
            days = pd.date_range(f"{y}-09-30", f"{y + 1}-03-31")
            x = d.reindex(days)
            assert x.notna().all() and (x >= 0).all() and (x < 100).all(), (code, y, x[~((x >= 0) & (x < 100))])
            apart += [abs(x[(x.index.month == m)].sum() - monthly.loc[y if m > 9 else y + 1, m]) for m in (10, 11, 12, 1, 2, 3)]
            leap = (days.month == 2) & (days.day == 29)
            v = x.to_numpy().copy()
            if leap.any():  # rain on 29 February goes to the 28th, so that every winter has 183 days
                n = int(np.flatnonzero(leap)[0])
                v[n - 1] += v[n]
            out[i, y - FIRST] = np.round(v[~leap] * 100)
        print(f"{code}: {len(d):,} days to {d.index.max():%Y-%m-%d}; daily sums miss the monthly totals by {np.median(apart):.1f} mm (median), {np.max(apart):.1f} mm at most")
    return out


def main():
    import shapely
    from shapely.geometry import LineString, Point, Polygon

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", type=Path, required=True)
    raw = ap.parse_args().raw / "rain"
    k, miss = picture_to_grid()
    print("tie points miss by km:", dict(zip(TIES, (miss / 1000).round(1))))
    grid = lambda pts: [tuple(np.array([x, y, 1.0]) @ k) for x, y in pts]  # noqa: E731
    ln, far = {p: v for p, v in LINES.items()}, {"n": (170, -200), "ne": (700, -200), "e": (700, 271), "se": (700, 372), "s": (195, 900), "w": (-300, 338), "sw": (-300, 900), "nw": (-300, -200)}
    shapes = {
        "NWEP": [far["n"], *ln["NWEP", "NEEP"], *ln["NWEP", "CEP"][1:], *ln["NWEP", "SWEP"][1:], far["w"], far["nw"]],
        "NEEP": [far["n"], *ln["NWEP", "NEEP"], *ln["NEEP", "CEP"][1:], far["e"], far["ne"]],
        "CEP": [*ln["NEEP", "CEP"], far["e"], far["se"], *ln["SEEP", "CEP"][::-1], *ln["SWEP", "CEP"][::-1][1:], *ln["NWEP", "CEP"][::-1][1:-1]],
        "SEEP": [*ln["SEEP", "CEP"], far["se"], (700, 900), far["s"], *ln["SWEP", "SEEP"][::-1][:-1]],
        "SWEP": [*ln["SWEP", "CEP"], *ln["SWEP", "SEEP"][1:], far["s"], far["sw"], far["w"], *ln["NWEP", "SWEP"][::-1][:-1]],
    }
    shapes = {c: Polygon(grid(p)) for c, p in shapes.items()}
    assert all(s.is_valid for s in shapes.values())
    lines = shapely.union_all([LineString(grid(p)) for p in LINES.values()])
    g = pd.read_csv(ROOT / "data/gauges.csv")
    e, n = Transformer.from_crs(4326, 27700, always_xy=True).transform(g.lon.to_numpy(), g.lat.to_numpy())
    rows = []
    for gid, x, y in zip(g.id, e, n):
        p = Point(x, y)
        hit = [c for c, s in shapes.items() if s.covers(p)]
        assert len(hit) == 1, (gid, hit)
        rows.append({"id": gid, "region": hit[0], "km_to_line": round(lines.distance(p) / 1000, 1)})
    r = pd.DataFrame(rows)
    r.to_csv(ROOT / "data/regions.csv", index=False)
    print(r.region.value_counts().to_string(), f"\n{(r.km_to_line < 10).mean():.0%} of gauges are within 10 km of a line")
    for name in ("Stapleford", "Teddington", "Kingston"):
        print(g[g["name"].str.contains(name)].merge(r, on="id")[["name", "river", "region", "km_to_line"]].to_string(header=False))
    np.savez_compressed(ROOT / "data/rain.npz", hundredths=rain(raw), regions=np.array(list(REGIONS)), first=FIRST)


if __name__ == "__main__":
    main()
