"""Turn the downloaded flows into the two small tables the tool needs.

    python scripts/build_data.py --raw <folder>

data/gauges.csv   the gauges, their river, place and usual flows
data/sectors.csv.gz  the middle of each postcode sector in England
data/winters.npz  daily flow from 1 October to 31 March for every winter since 1990, as whole numbers on a log scale
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
FIRST, LAST = 1990, 2026  # winters by the year they start in; the last one is still running
FLOOR = 0.001  # m3/s; a dry river is not minus infinity
STEP = 0.005  # of a natural log: half a per cent
WANT = 25  # complete winters


def winter_days(year):
    d = pd.date_range(f"{year}-10-01", f"{year + 1}-03-31")
    d = d[~((d.month == 2) & (d.day == 29))]
    return d.insert(0, pd.Timestamp(f"{year}-09-30"))


def sectors(raw):
    """Mean position of the postcodes in each sector, from Code-Point Open."""
    out = []
    for f in sorted((raw.parent / "os/codepo").glob("*.csv")):
        if len(f.stem) > 2:
            continue
        d = pd.read_csv(f, header=None, usecols=[0, 1, 2, 3, 4], names=["pc", "quality", "e", "n", "country"])
        d = d[(d.country == "E92000001") & (d.quality < 90) & (d.e > 0)]
        pc = d.pc.str.replace(" ", "")
        out.append(d.assign(sector=pc.str[:-3] + " " + pc.str[-3]).groupby("sector")[["e", "n"]].mean())
    s = pd.concat(out)
    lon, lat = Transformer.from_crs(27700, 4326, always_xy=True).transform(s.e.to_numpy(), s.n.to_numpy())
    pd.DataFrame({"sector": s.index, "lat": lat.round(4), "lon": lon.round(4)}).sort_values("sector").to_csv(ROOT / "data/sectors.csv.gz", index=False)
    print(len(s), "postcode sectors")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", type=Path, required=True)
    raw = ap.parse_args().raw / "rivers"
    sectors(raw)
    stations = {s["notation"]: s for s in json.loads((raw / "stations.json").read_text())}
    years = range(FIRST, LAST + 1)
    grids = {y: winter_days(y) for y in years}
    rows, arrays, out = [], [], {}
    for f in sorted((raw / "flow").glob("*.csv.gz")):
        sid = f.name[:-7]
        s = stations[sid]
        d = pd.read_csv(f, parse_dates=["date"]).drop_duplicates("date").set_index("date").flow
        why = None
        if d.empty or d.index.max() < pd.Timestamp("2026-12-01"):
            why = "no recent flow"
        elif (d < 0).mean() > 0.001:
            why = "flow runs backwards (tide or structure)"
        elif d.median() < 0.01:
            why = "very small or often dry"
        if why:
            out[why] = out.get(why, 0) + 1
            continue
        d = d.clip(lower=FLOOR)
        a = np.full((len(years), 183), np.nan)
        for i, y in enumerate(years):
            x = d.reindex(grids[y]).interpolate(limit=5, limit_area="inside")
            a[i] = x.to_numpy()
        full = np.isfinite(a).all(1)
        if full[:-1].sum() < WANT:
            out["fewer than 25 complete winters"] = out.get("fewer than 25 complete winters", 0) + 1
            continue
        a[:-1][~full[:-1]] = np.nan
        q = {f"q{p}": round(float(np.quantile(d, 1 - p / 100)), 4) for p in (20, 30, 50, 70, 95)}
        river = s.get("riverName") or ""
        rows.append({"id": sid, "name": s["label"], "river": river if isinstance(river, str) else river[0], "lat": round(s["lat"], 5), "lon": round(s["long"], 5), "winters": int(full[:-1].sum()), **q})
        arrays.append(a)
    code = np.round(np.log(np.array(arrays) / FLOOR) / STEP)
    code = np.where(np.isfinite(code), code + 1, 0).astype(np.uint16)  # 0 means missing
    # differences from day to day are small, so the file is too
    np.savez_compressed(ROOT / "data/winters.npz", delta=np.diff(code.astype(np.int32), axis=2, prepend=0).astype(np.int32).astype(np.uint16), first=FIRST)
    pd.DataFrame(rows).to_csv(ROOT / "data/gauges.csv", index=False)
    print(len(rows), "gauges kept;", out, f"{(ROOT / 'data/winters.npz').stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
