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


def clearly(v, winters=3):
    """A pass in results/metrics.json: enough winters, and the low end of the gain above zero in the miss of the middle number and in the score of the spread."""
    return "score" in v and v["score"]["winters"] >= winters and v["score"]["range"][0] > 0 and v["middle_number"]["range"][0] > 0


def test_a_line_is_shown_only_where_every_group_passed():
    m, t = metrics()["rain_cases"], tables.rain_tests()
    assert t["show"] == m["show"] and t["settings"] == m["settings"]
    shown = set()
    for region, cases in m["by_region"].items():
        for x, v in cases.items():
            whole = v["winters"] >= 3 and v["range"][0] > 0 and v["middle_number"]["range"][0] > 0 and all(n["range"][0] > 0 and n["off_range"][0] > 0 for n in v["nearby_settings"].values())
            for d in v["by_date"]:
                for q in v["by_flow"]:
                    for s in v["by_kind"]:
                        ok = whole and clearly(v["by_date"][d]) and clearly(v["by_flow"][q]) and clearly(v["by_kind"][s]) and clearly(v["by_date_and_flow"][d][q])
                        assert ok == (m["show"][region][x][d][q][s] == "yes"), (region, x, d, q, s)
                        if ok:
                            shown.add((region, x, d, q, s))
                            own = v["by_date_flow_and_kind"][d][q][s]  # the line quotes this group, which has to pass as well
                            assert clearly(own) and t["tests"][region][x]["quoted"][d][q][s] == [own["middle_number"][n] for n in ("line", "outlook", "winters")]
    # README, METHOD, the page and the picture say in words that this is all there is
    assert shown == {("SWEP", "80", "1 November", q, "middle") for q in ("q20", "q30")}
    assert m["count"]["lines_that_pass_in_their_region"] == 1 and m["count"]["groups_shown_for_some_river"] == 2


def test_the_miss_in_the_sentence_is_that_of_the_middle_number():
    """The middle number as the tool prints it, asked for the test winters themselves with only the winters before them, against the real days. Only rivers of the kind the line is shown on."""
    from farm_reservoirs.model import SEASON_LAST, replay, state

    t, m = tables.rain_tests(), metrics()["rain_cases"]
    g = tables.gauges().join(tables.regions())
    day, mine, outlook = t["dates"]["1 November"], [], []
    rain, first = tables.rain("SWEP")
    for row in np.flatnonzero((g.region == "SWEP") & g.kind.between(3, 6)):
        r, a = g.iloc[row], tables.winters(row)[0][: len(rain)]
        s, ok = t["settings"]["middle"], np.isfinite(a).all(1)
        fell = rain[:, day + 1 : SEASON_LAST + 1].sum(1)
        for w in range(2014 - first, len(rain)):
            if not ok[w] or not 0.7 <= fell[w] / fell[:w].mean() < 0.9:
                continue
            use = np.flatnonzero(ok[:w])
            ahead = replay(a[use], state(a[w], day), day, r.keep, r.fade)
            x, u = rain_case(ahead, fell[use] / fell[:w].mean(), 0.8, s["pull"], s["lag"], s["width"])
            real = (a[w, day + 1 : SEASON_LAST + 1] > np.log(r.q30)).sum()
            mine.append(abs(int(weighted_quantile((x > np.log(r.q30)).sum(1), u, 0.5) + 0.5) - real))
            outlook.append(abs(int(np.median((ahead > np.log(r.q30)).sum(1)) + 0.5) - real))
    want = m["by_region"]["SWEP"]["80"]["by_date_flow_and_kind"]["1 November"]["q30"]["middle"]["middle_number"]
    assert [round(float(np.mean(mine)), 1), round(float(np.mean(outlook)), 1)] == [want["line"], want["outlook"]]
    text = ask(early(), NOVEMBER)["cases"][1]["text"]
    assert f"on rivers like this one, neither slow nor fast, the middle number was {want['line']:.1f} days from what happened on average, and that of the outlook above {want['outlook']:.1f}." in text and f"In the {want['winters']} test winters" in text


NOVEMBER = dt.date(2026, 11, 10)


def early(near=False, kinds=(3, 4, 5, 6)):
    """A gauge in the south west for which the 80% line is shown early in November (rivers neither slow nor fast)."""
    g = tables.gauges().join(tables.regions())
    return g[(g.region == "SWEP") & g.kind.isin(kinds) & ((g.km_to_line < 10) == near)].index[0]


@pytest.mark.parametrize("region", ["SEEP", "SWEP", "CEP", "NWEP", "NEEP"])
@pytest.mark.parametrize("day,since", [(dt.date(2026, 12, 21), "22 December 2026"), (NOVEMBER, "11 November 2026")])
def test_every_line_starts_with_if_and_carries_the_caution(region, day, since):
    r = ask(one_in(region), day)
    assert [c["percent_of_usual_rain"] for c in r["cases"]] == [100, 80, 60]
    assert all(c["text"].startswith("If the rest of the winter is ") for c in r["cases"])
    assert "not the Environment Agency's cases" in r["note"] and f"from {since} to 31 March" in r["note"] and "no chance for any" in r["note"]
    assert ("No rain line passed our test for a question like this one" in r["note"]) == (not any(c["shown"] for c in r["cases"]))
    for c in r["cases"]:
        assert c["shown"] == ("days_above_hands_off" in c) == ("not shown" not in c["text"])
        assert "chance" not in c["text"] and "will" not in c["text"].split() and "days out" not in c["text"] and "{" not in c["text"]


@pytest.mark.parametrize("day,shown,why", [("2026-10-31", False, "for dates from 1 November to 1 February"), ("2026-11-01", True, ""), ("2026-11-16", True, ""), ("2026-11-17", False, "asked around 1 December"),
                                           ("2026-12-28", False, "asked around 1 January"), ("2027-02-01", False, "only 2 had that much rain from about 1 February on"), ("2027-02-02", False, "for dates from")])
def test_only_for_the_time_of_the_winter_that_passed(day, shown, why):
    c = ask(early(), dt.date.fromisoformat(day))["cases"][1]
    assert c["shown"] is shown and why in c["text"], c["text"]


def test_only_for_the_flows_and_rivers_that_passed():
    r = tables.gauges().loc[early()]
    line = lambda flow, g=r: tool.outlook(g["id"], float(flow), today=NOVEMBER, flow_now=float(g.q70))["if_the_rest_of_the_winter_is"]["cases"][1]  # noqa: E731
    assert line(r.q20)["shown"] and line(r.q30)["shown"]
    assert "at a hands-off flow like yours" in line(r.q50)["text"] and not line(r.q50)["shown"]
    assert "not tested at a hands-off flow" in line(r.q20 * 3)["text"] and "not tested at a hands-off flow" in line(r.q70 / 5)["text"]
    for kinds, words in (((0, 1, 2), "on slow rivers"), ((7, 8, 9), "on fast rivers")):
        g = tables.gauges().loc[early(kinds=kinds)]
        assert words in line(g.q30, g)["text"]


def test_the_nearest_tested_flow():
    from farm_reservoirs.rain import flow_band

    t = [3.0, 2.0, 1.0, 0.0]
    assert [flow_band(t, x) for x in (3.6, 3.5, 2.6, 2.4, 0.4, -0.5, -0.6)] == [None, 0, 0, 1, 3, 3, None]


def test_a_gauge_near_a_line_says_so():
    assert "within 10 km of the line" in ask(early(near=True), NOVEMBER)["note"] and "within 10 km" not in ask(early(), NOVEMBER)["note"]


def test_command_line_prints_the_cases(capsys):
    from farm_reservoirs.cli import main

    assert main(["outlook", one_in("SWEP"), "--hands-off", "0.2", "--flow", "0.1", "--date", "2026-12-21"]) == 0
    out = capsys.readouterr().out
    assert out.count("\nIf the rest of the winter is ") == 3 and "not the Environment Agency's cases" in out and "No rain line passed our test" in out


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_page_and_tool_say_the_same():
    g = tables.gauges().join(tables.regions())
    some = [*np.linspace(0, len(g) - 1, 110).astype(int), *np.flatnonzero(g.region == "SWEP")[::3]]
    cases = [{"id": g.index[i], "now": float(g.q50.iloc[i]), "hof": float(g[q].iloc[i]) * f, "day": d}
             for i in some for d, q, f in (("2026-11-10", "q30", 1), ("2026-11-16", "q20", 1.02), ("2026-12-28", "q50", 0.9), ("2027-02-01", "q70", 1), ("2026-11-10", "q20", 4), ("2028-02-28", "q30", 1))]
    page = (ROOT / "docs/index.html").read_text()
    (ROOT / "tests/.page.json").write_text(re.search(r"const DATA=(\{.*\});\n", page)[1])
    js = f"""
const o=require({json.dumps(str(ROOT / 'scripts/outlook.js'))}),fs=require('fs'),D=JSON.parse(fs.readFileSync({json.dumps(str(ROOT / 'tests/.page.json'))},'utf8'));
const R=D.rain,raw=Buffer.from(R.data,'base64'),rows=o.unpackRain(raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.length),R.codes);R.codes.forEach(c=>R.regions[c].rows=rows[c]);
const P=Object.fromEntries(D.points.map(p=>[p[0],p]));
console.log(JSON.stringify({json.dumps(cases)}.map(c=>{{const b=fs.readFileSync({json.dumps(str(ROOT / 'docs/g') + '/')}+c.id+'.bin'),river=o.unpack(b.buffer.slice(b.byteOffset,b.byteOffset+b.length)),p=P[c.id];
const x=o.rainCases(R,{{region:p[20],kind:p[19],near:p[21],flows:[p[22],p[7],p[8],p[9]]}},river,c.day,c.now,c.hof,p[5],p[6]);return [...x.cases.map(k=>k.text),x.note]}})))"""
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
    against = lambda v: f"{v['line']:.1f} days from what happened, against {v['outlook']:.1f}"  # noqa: E731
    page, n, by, count, middle = (ROOT / "docs/index.html").read_text(), rain["not_in_a_case"], rain["by_region"], rain["count"], long["middle_number"]
    south_west = by["SWEP"]["80"]
    for q, share in (("q20", 20), ("q30", 30)):  # the groups that are shown, see test_a_line_is_shown_only_where_every_group_passed
        v, every = south_west["by_date_flow_and_kind"]["1 November"][q]["middle"]["middle_number"], south_west["by_date_and_flow"]["1 November"][q]["middle_number"]
        assert f"passed {share}% of the year | {v['winters']} | {v['line']:.1f} | {v['outlook']:.1f} | {pct(v)} |" in readme
        assert f"{v['line']:.1f} {'days ' if q == 'q20' else ''}against {v['outlook']:.1f} at the" in method and f"{every['line']:.1f} against {every['outlook']:.1f}" in method
    dry = [rain["passed"][r][x]["whole"] for r in by for x in ("80", "60")]
    assert (len(dry), sum(a != "few winters" for a in dry), dry.count("yes")) == (10, 4, 1) and "Of the ten dry cases (about 80% and 60%, five regions each) four could be tested, and this one passed" in readme
    for text in (readme, method):
        for want in (against(middle), f"{middle['better_by']:.0%} closer (range {middle['range'][0]:.0%} to {middle['range'][1]:.0%})", f"{middle['winters_better']} of {middle['winters']} winters", f"held {long['likely_range_holds']:.0%}",
                     against(by["SEEP"]["60"]["middle_number"])):
            assert want in text, want
    for name, v in (("All cases", rain["all"]), *[(f"About {x}%", rain["england"][x]) for x in ("100", "80")], ("About 60% (two winters)", rain["england"]["60"])):
        assert f"| {name} | {v['middle_number']['line']:.1f} | {v['middle_number']['outlook']:.1f} | {pct(v['middle_number'])} | {pct(v)} |" in method, name
    own = m["rain_cases_long"]["the_line_that_is_shown"]["south west, 80%, 1 November, two highest flows, middle rivers"]
    whole, january = m["rain_cases_long"]["by_region"]["SWEP"]["80"]["middle_number"], south_west["by_date"]["1 January"]["middle_number"]
    for want in (f"{n['over_110']} of {n['region_winter_dates']}", f"{rain['all']['better_than_tuned_rule']:.0%} closer than that rule", f"{pct(rain['march'])} in the score", pct(rain["under_70_with_the_driest"]),
                 f"held {rain['all']['likely_range_holds']:.0%}", f"{rain['all']['middle_number_rivals']['usual_times_share_off']:.1f} days from what happened, far worse", f"older winters: {rain['all']['middle_number_rivals']['tuned_share_off']:.1f} days",
                 *[f"{v['pull']} | {v['lag']} | {v['width']}" for v in rain["settings"].values()], "had " + ", ".join(str(by[r]["60"]["winters"]) for r in list(by)[:4]) + f" and {by['NEEP']['60']['winters']} test winters",
                 f"({by['SEEP']['100']['middle_number']['line']:.1f} days against {by['SEEP']['100']['middle_number']['outlook']:.1f}, and {by['NWEP']['100']['middle_number']['line']:.1f} against {by['NWEP']['100']['middle_number']['outlook']:.1f})",
                 f"{january['line']:.1f} days from what happened, against {january['outlook']:.1f}", f"{long['better_by']:.0%} closer ({long['range'][0]:.0%} to {long['range'][1]:.0%})",
                 f"There are {count['groups']} such groups, and {count['groups_with_three_winters']} have three winters", f"{count['groups_that_pass_alone']} groups pass alone, {count['groups_shown_for_some_river']} pass every step",
                 f"{own['middle_number']['line']:.1f} days against {own['middle_number']['outlook']:.1f} over {own['winters']} winters, {own['middle_number']['better_by']:.0%} closer ({own['middle_number']['range'][0]:.0%} to {own['middle_number']['range'][1]:.0%})",
                 f"{whole['better_by']:.0%} closer ({whole['range'][0]:.0%} to {whole['range'][1]:.0%})"):
        assert want in method, want
    assert sum(y >= 2014 for y in own["which"]) == 2 and max(by[r]["60"]["winters"] for r in by) == 2
    assert south_west["by_flow"]["q70"]["middle_number"]["range"][1] < 0  # "clearly worse"
    # "From 17 November on" no line is shown: no other date than 1 November passed, and that one is the nearest up to 16 November
    assert not any(v == "yes" for d in rain["show"].values() for x in d.values() for date, f in x.items() if date != "1 November" for k in f.values() for v in k.values())
    assert "From 17 November on" in readme and "From 17 November on" in page and "days out" not in readme + method + page
    for r in by:
        assert f"{by[r]['80']['middle_number']['line']} against {by[r]['80']['middle_number']['outlook']}" in page or by[r]["80"]["winters"] < 3


def test_the_examples_in_the_readme():
    readme = (ROOT / "README.md").read_text()
    r = tool.outlook("Greenham", 1.0, today=NOVEMBER, flow_now=0.284)["if_the_rest_of_the_winter_is"]["cases"][1]
    assert r["shown"] and r["text"] in readme, r["text"]
    r = tool.outlook("1c1e42b5-f8e3-4811-b5cc-37330e028d61", 0.24, today=dt.date(2026, 12, 21), flow_now=0.005)["if_the_rest_of_the_winter_is"]["cases"][1]
    assert not r["shown"] and r["text"] in readme, r["text"]
