"""The rain cases: the sums, where each may be shown, the same sentences on the page, and the numbers in the words."""

import datetime as dt
import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from farm_reservoirs import tables, tool
from farm_reservoirs.model import rain_case, rain_share, weighted_quantile

ROOT = Path(__file__).resolve().parents[1]
CASES = ("100", "80", "60")


def metrics():
    return json.loads((ROOT / "results/metrics.json").read_text())


def ask(gid, day=dt.date(2026, 12, 21)):
    r = tables.gauges().loc[gid]
    return tool.outlook(gid, float(r.q30), today=day, flow_now=float(r.q50))["if_the_rest_of_the_winter_is"]


def one_in(region, near=False):
    g = tables.gauges().join(tables.regions())
    return g[(g.region == region) & ((g.km_to_line < 10) == near)].index[0]


def test_equal_weights_are_the_ordinary_quantile():
    x = np.random.default_rng(1).integers(0, 90, 35)
    assert np.allclose(weighted_quantile(x, np.ones(35), [0.1, 0.5, 0.9]), np.quantile(x, [0.1, 0.5, 0.9]))
    assert weighted_quantile(np.array([1, 2, 50]), np.array([1, 1, 1e-9]), 0.5) < 2.01


def test_wetter_winters_are_moved_down_and_near_ones_count_more():
    ahead, share = np.zeros((3, 100)), np.array([0.6, 1.0, 1.4])
    x, w = rain_case(ahead, share, 0.6, 0.5, 40, 0.2)
    assert np.allclose(x[0], 0) and (x[1] < 0).all() and (x[2] < x[1]).all() and np.all(np.diff(x[2]) < 0)
    assert w.sum() == pytest.approx(1) and w[0] > w[1] > w[2]
    assert np.array_equal(rain_case(ahead, share, 0.8, 0.0, 10, 0.1)[0], ahead)


def test_share_uses_only_the_days_to_come():
    rain = np.random.default_rng(2).random((5, 183))
    a = rain_share(rain, 80)
    rain[:, :81] += 9
    assert np.array_equal(a, rain_share(rain, 80)) and a.mean() == pytest.approx(1)


def test_rain_table_against_the_met_office_monthly_totals():
    # HadCEP and HadSEEP monthly files, mm: January 2024 and December 2023 (positions 93 to 123 and 62 to 92)
    a, first = tables.rain("CEP")
    assert a.shape == (36, 183) and first == 1990
    assert a[2023 - first, 93:124].sum() == pytest.approx(57.3, abs=1) and a[2023 - first, 62:93].sum() == pytest.approx(114.5, abs=1)
    assert a[2024 - first, 152:].sum() == pytest.approx(15.3, abs=1)  # March 2025, very dry


def test_every_gauge_has_a_region_and_known_places_are_right():
    g = tables.gauges().join(tables.regions())
    assert g.region.notna().all() and set(g.region) == set(tables.rain_tests()["names"])
    assert set(g[(g.lat < 50.9) & (g.lon < -3.5)].region) == {"SWEP"}  # Devon and Cornwall
    assert set(g[(g.lat < 51.4) & (g.lon > 0)].region) == {"SEEP"}  # Kent and East Sussex
    assert set(g[(g.lat > 52.3) & (g.lon > 0)].region) == {"CEP"}  # Norfolk, the Fens and most of Suffolk
    assert set(g[(g.lat > 54.2) & (g.lat < 54.8) & (g.lon < -2.7)].region) == {"NWEP"}  # Cumbria
    assert set(g[(g.lat > 53.8) & (g.lat < 55) & (g.lon > -1.7) & (g.lon < -0.8)].region) == {"NEEP"}  # Durham and north Yorkshire


def test_a_case_is_shown_only_where_it_passed():
    m, t = metrics()["rain_cases"], tables.rain_tests()
    assert t["show"] == m["show"] and t["settings"] == m["settings"]
    for region, cases in m["by_region"].items():
        got = {str(c["percent_of_usual_rain"]): c["shown"] for c in ask(one_in(region))["cases"]}
        for x, v in cases.items():
            passed = v["winters"] >= 3 and v["range"][0] > 0 and all(n["range"][0] > 0 for n in v["nearby_settings"].values())
            assert got[x] == passed == (m["show"][region][x] == "yes"), (region, x)
            assert t["tests"][region][x]["winters"] == v["winters"]
    assert not any(v["60"] == "yes" for v in m["show"].values())  # README, METHOD and the page say so


@pytest.mark.parametrize("region", ["SEEP", "SWEP", "CEP", "NWEP", "NEEP"])
def test_every_line_starts_with_if_and_carries_the_caution(region):
    r = ask(one_in(region))
    assert [c["percent_of_usual_rain"] for c in r["cases"]] == [100, 80, 60]
    assert all(c["text"].startswith("If the rest of the winter is ") for c in r["cases"])
    assert "not the Environment Agency's cases" in r["note"] and "from 22 December 2026 to 31 March" in r["note"] and "no chance for any" in r["note"]
    for c in r["cases"]:
        assert c["shown"] == ("days_above_hands_off" in c) == ("not shown" not in c["text"])
        assert "chance" not in c["text"] and "will" not in c["text"].split()


@pytest.mark.parametrize("day,shown", [("2026-10-31", False), ("2026-11-01", True), ("2027-02-01", True), ("2027-02-02", False), ("2028-02-29", False)])
def test_only_on_dates_that_were_tested(day, shown):
    assert ask(one_in("SWEP"), dt.date.fromisoformat(day))["cases"][1]["shown"] is shown


def test_a_gauge_near_a_line_says_so():
    assert "within 10 km of the line" in ask(one_in("SWEP", True))["note"] and "within 10 km" not in ask(one_in("SWEP"))["note"]


def test_command_line_prints_the_cases(capsys):
    from farm_reservoirs.cli import main

    assert main(["outlook", one_in("SWEP"), "--hands-off", "0.2", "--flow", "0.1", "--date", "2026-12-21"]) == 0
    out = capsys.readouterr().out
    assert out.count("\nIf the rest of the winter is ") == 3 and "not the Environment Agency's cases" in out


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_page_and_tool_say_the_same():
    g = tables.gauges().join(tables.regions())
    cases = [{"id": g.index[i], "now": float(g.q50.iloc[i]), "hof": float(g.q30.iloc[i]), "day": d} for i in np.linspace(0, len(g) - 1, 150).astype(int) for d in ("2026-11-20", "2026-12-28", "2027-02-01", "2028-02-28")]
    page = (ROOT / "docs/index.html").read_text()
    (ROOT / "tests/.page.json").write_text(re.search(r"const DATA=(\{.*\});\n", page)[1])
    js = f"""
const o=require({json.dumps(str(ROOT / 'scripts/outlook.js'))}),fs=require('fs'),D=JSON.parse(fs.readFileSync({json.dumps(str(ROOT / 'tests/.page.json'))},'utf8'));
const R=D.rain,raw=Buffer.from(R.data,'base64'),rows=o.unpackRain(raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.length),R.codes);R.codes.forEach(c=>R.regions[c].rows=rows[c]);
const P=Object.fromEntries(D.points.map(p=>[p[0],p]));
console.log(JSON.stringify({json.dumps(cases)}.map(c=>{{const b=fs.readFileSync({json.dumps(str(ROOT / 'docs/g') + '/')}+c.id+'.bin'),river=o.unpack(b.buffer.slice(b.byteOffset,b.byteOffset+b.length)),p=P[c.id];
const x=o.rainCases(R,{{region:p[20],kind:p[19],near:p[21]}},river,c.day,c.now,c.hof,p[5],p[6]);return [...x.cases.map(k=>k.text),x.note]}})))"""
    try:
        got = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    finally:
        (ROOT / "tests/.page.json").unlink()
    for c, page_says in zip(cases, got):
        r = tool.outlook(c["id"], c["hof"], today=dt.date.fromisoformat(c["day"]), flow_now=c["now"])["if_the_rest_of_the_winter_is"]
        assert page_says == [*[k["text"] for k in r["cases"]], r["note"]], c


def test_the_words_have_the_numbers_of_the_results():
    m, readme, method = metrics(), (ROOT / "README.md").read_text(), (ROOT / "docs/METHOD.md").read_text()
    rain, long = m["rain_cases"], m["rain_cases_long"]["england"]["60"]
    pct = lambda v: f"{v['better_by']:.0%} ({v['range'][0]:.0%} to {v['range'][1]:.0%})"  # noqa: E731
    for region, cases in rain["by_region"].items():
        for x, v in cases.items():
            if rain["show"][region][x] == "yes":
                name = tables.rain_tests()["names"][region].capitalize()
                want = f"| {name}, about {x}% | {v['winters']} | {v['method']:.1f} | {v['outlook']:.1f} | {pct(v)} |"
                assert want in readme, want
    dry, n = rain["england"]["60"], rain["not_in_a_case"]
    for text in (readme, method):
        for want in (f"{long['better_by']:.0%} closer", f"{long['range'][0]:.0%} to {long['range'][1]:.0%}", f"{long['winters_better']} of {long['winters']} winters", f"held {long['likely_range_holds']:.0%}"):
            assert want in text, want
    for want in (f"{long['method']:.1f} days against {long['outlook']:.1f}", f"{n['over_110']} of {n['region_winter_dates']}", pct(rain["all"]), f"{rain['all']['better_than_tuned_rule']:.0%}",
                 pct(rain["march"]), pct(rain["under_70_with_the_driest"]), f"{rain['all']['likely_range_holds']:.0%}", f"{dry['method']:.1f} days against {dry['outlook']:.1f}", f"{rain['all']['rivals']['usual_times_share']:.1f}",
                 *[f"{v['pull']} | {v['lag']} | {v['width']}" for v in rain["settings"].values()], *[f"{rain['by_region'][r]['60']['winters']}" for r in rain["by_region"]]):
        assert want in method, want
    shown = sum(v == "yes" for r in rain["show"].values() for v in r.values())
    assert f"{shown} of 15" in readme and f"{shown} of 15" in (ROOT / "docs/index.html").read_text()


def test_the_example_in_the_readme():
    r = tool.outlook("Little Puddle", 0.154, today=dt.date(2026, 12, 28), flow_now=0.086)["if_the_rest_of_the_winter_is"]["cases"][1]
    assert r["shown"] and r["text"] in (ROOT / "README.md").read_text(), r["text"]
