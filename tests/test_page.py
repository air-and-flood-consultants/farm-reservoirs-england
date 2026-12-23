"""The page does the same sums as the tool, and the README gives the numbers in results/metrics.json."""

import datetime as dt
import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from farm_reservoirs import tables, tool

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_page_and_tool_agree():
    g = tables.gauges()
    cases = []
    for i in np.linspace(0, len(g) - 1, 120).astype(int):
        r = g.iloc[i]
        cases.append({"id": r.id, "now": float(r.q70), "hof": float(r.q30), "keep": float(r.keep), "fade": float(r.fade)})
    js = f"""
const o=require({json.dumps(str(ROOT / 'scripts/outlook.js'))}),fs=require('fs');
const out={json.dumps(cases)}.map(c=>{{const b=fs.readFileSync({json.dumps(str(ROOT / 'docs/g') + '/')}+c.id+'.bin');
const river=o.unpack(b.buffer.slice(b.byteOffset,b.byteOffset+b.length));const x=o.outlook(river,o.position('2026-12-21'),c.now,c.hof,c.keep,c.fade,2000,80000);
return [x.spread,x.usualSpread,x.fill,x.fillUsual,river.rows.length]}});
console.log(JSON.stringify({{out,pos:['2026-10-01','2028-02-29','2028-03-01','2027-03-24','2027-03-25','2026-06-01'].map(o.position)}}))"""
    got = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert got["pos"] == [1, 151, 152, 175, None, None]
    for c, (spread, usual, fill, fill_usual, n) in zip(cases, got["out"]):
        r = tool.outlook(c["id"], c["hof"], "m3s", 2000, 80000, dt.date(2026, 12, 21), c["now"])
        assert n == r["complete_winters"]
        q = [int(x + 0.5) for x in spread], [int(x + 0.5) for x in usual]
        assert q[0] == [r["days_above_hands_off"]["likely_range"][0], r["days_above_hands_off"]["middle"], r["days_above_hands_off"]["likely_range"][1]], c
        assert q[1] == [r["in_a_usual_winter"]["likely_range"][0], r["in_a_usual_winter"]["middle"], r["in_a_usual_winter"]["likely_range"][1]], c
        assert abs(fill - r["reservoir"]["chance_of_filling"]) <= 0.006 and abs(fill_usual - r["reservoir"]["chance_in_a_usual_winter"]) <= 0.006


def test_readme_numbers():
    m, text = json.loads((ROOT / "results/metrics.json").read_text()), (ROOT / "README.md").read_text()
    want = [f"{m['gauges']:,} gauges", f"{m['all']['model']:.1f}", f"{m['all']['usual']:.1f}", f"{m['against_today']['today']:.1f}"]
    for k in ("all", "slow_rivers", "fast_rivers", "dry_start", "very_dry_start", "east", "east_dry_start"):
        want.append(f"{m[k]['better_by']:.0%} ({m[k]['range'][0]:.0%} to {m[k]['range'][1]:.0%})")
    missing = [w for w in want if w not in text]
    assert not missing, missing


def test_public_text():
    for f in [*ROOT.glob("*.md"), ROOT / "docs/index.html", *(ROOT / "src").rglob("*.py")]:
        t = f.read_text()
        assert "\u2014" not in t and "\u2013" not in t, f
        assert not re.search(r"[\w.]+@[\w.]+\.(com|net|uk)", t), f
