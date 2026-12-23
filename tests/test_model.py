import datetime as dt

import numpy as np
import pytest

from farm_reservoirs import live, tables, tool
from farm_reservoirs.model import SEASON_LAST, crps, replay, state


@pytest.fixture(scope="module")
def gauge():
    g = tables.gauges()
    return g.loc["1c1e42b5-f8e3-4811-b5cc-37330e028d61"]


def fake_winters(n=5):
    rng = np.random.default_rng(0)
    return np.log(1 + rng.random((n, 183)))


def test_no_memory_is_the_usual_winter():
    past = fake_winters()
    assert np.array_equal(replay(past, 3.0, 80, 0.0, 5), past[:, 81:])


def test_a_winter_that_starts_as_today_is_not_moved():
    past = fake_winters()
    out = replay(past, state(past, 80)[2], 80, 1.0, 40)
    assert np.allclose(out[2], past[2, 81:])


def test_the_gap_fades():
    past = np.zeros((1, 183))
    out = replay(past, -1.0, 80, 1.0, 20)[0]
    assert out[0] == pytest.approx(-np.exp(-1 / 20)) and np.all(np.diff(out) > 0) and abs(out[-1]) < 0.01


def test_nothing_after_today_is_used():
    past = fake_winters()
    a = state(past, 80)
    past[:, 81:] += 5
    assert np.array_equal(a, state(past, 80))


def test_crps_by_hand():
    assert crps(np.array([4.0, 4.0]), 4) == 0
    assert crps(np.array([0.0, 10.0]), 5) == pytest.approx(5 - 0.5 * 10)
    assert crps(np.array([2.0, 2.0]), 5) == 3


@pytest.mark.parametrize("day,n", [("2026-10-01", 1), ("2026-12-21", 82), ("2027-02-28", 151), ("2027-03-01", 152), ("2028-02-29", 151), ("2028-03-01", 152), ("2027-03-24", 175)])
def test_dates(day, n):
    d = dt.date.fromisoformat(day)
    assert tool.position(d) == n
    if not (d.month == 2 and d.day == 29):
        assert tool._date(d, n) == d


@pytest.mark.parametrize("day", ["2026-09-30", "2027-03-25", "2026-06-01"])
def test_out_of_season(day):
    with pytest.raises(tool.NotFound):
        tool.position(dt.date.fromisoformat(day))


def test_tables_agree():
    g = tables.gauges()
    assert g.id.is_unique and g[["keep", "fade", "kind"]].notna().all().all()
    assert ((g.q20 >= g.q30) & (g.q30 >= g.q50) & (g.q50 >= g.q70) & (g.q70 >= g.q95)).all()
    for i in (0, len(g) // 2, len(g) - 1):
        a, first = tables.winters(i)
        assert first == 1990 and a.shape[1] == 183 and np.isfinite(a[:-1]).all(1).sum() == g.winters.iloc[i] >= 25


def test_a_higher_licence_flow_never_gives_more_days(gauge):
    d = dt.date(2026, 12, 21)
    x = [tool.outlook(gauge.id, h, today=d, flow_now=0.05)["days_above_hands_off"]["middle"] for h in (0.01, 0.1, 0.24, 0.6, 3)]
    assert x == sorted(x, reverse=True)


def test_a_fuller_river_never_gives_fewer_days(gauge):
    d = dt.date(2026, 12, 21)
    x = [tool.outlook(gauge.id, 0.24, today=d, flow_now=f)["days_above_hands_off"]["middle"] for f in (0.002, 0.02, 0.2, 1.0)]
    assert x == sorted(x)


def test_units(gauge):
    d = dt.date(2026, 12, 21)
    a = tool.outlook(gauge.id, 0.25, "m3s", 2000, 80000, d, 0.05)
    b = tool.outlook(gauge.id, 0.25 * 86.4, "mld", 2000, 80000, d, 0.05 * 86.4)
    assert a["days_above_hands_off"] == b["days_above_hands_off"] and a["reservoir"] == b["reservoir"]


def test_volume_never_more_than_the_pump_or_the_river():
    v = tool._volume(np.log(np.array([[1.0, 2.0, 0.5]])), 1.0, 10.0)
    assert v[0] == pytest.approx(10.0)
    v = tool._volume(np.log(np.array([[1.05]])), 1.0, 10.0)
    assert v[0] == pytest.approx(0.05 * 86.4)


def test_wrong_questions(gauge):
    d = dt.date(2026, 12, 21)
    with pytest.raises(ValueError):
        tool.outlook(gauge.id, 0, today=d, flow_now=1)
    with pytest.raises(ValueError):
        tool.outlook(gauge.id, 1, today=d, flow_now=1, pump_m3_a_day=100)
    with pytest.raises(tool.NotFound):
        tool.find("no such river at all")
    with pytest.raises(tool.NotFound):
        tool.find("56.5, -3.2")


def test_find():
    near = tool.find("CB22 3AB")
    assert {"Babraham", "Stapleford"} <= {x["name"] for x in near[:3]} and [x["km_away"] for x in near] == sorted(x["km_away"] for x in near)
    assert all("rhee" in (x["name"] + str(x["river"])).lower() for x in tool.find("River Rhee"))


def test_postcode_district_is_not_a_sector():
    assert tool._postcode("PE13") == "PE13" and tool._postcode("pe1 3") == "PE1 3" and tool._postcode("PE133AB") == "PE13 3" and tool._postcode("CB2 1TN") == "CB2 1"
    assert tool._postcode("Rhee") is None
    whole, part = tool.find("PE13 1AB", most=1)[0], tool.find("PE13", most=1)[0]
    assert abs(whole["lat"] - part["lat"]) < 0.3 and abs(whole["lon"] - part["lon"]) < 0.3


def test_flow_in_the_wrong_unit(gauge):
    d = dt.date(2026, 12, 21)
    assert "check" in tool.outlook(gauge.id, 20.7, today=d, flow_now=0.1) and "check" not in tool.outlook(gauge.id, 20.7, "mld", today=d, flow_now=8.6)
    assert "check" in tool.outlook(gauge.id, 0.24, "mld", today=d, flow_now=8.6)  # the other way round


def test_unit_mistakes_are_caught_nearly_everywhere():
    g, w = tables.gauges(), tool.ML_A_DAY
    assert (g.q50 * w > 15 * g.q30).mean() > 0.97 and (g.q30 / w < np.maximum(g.q95 / 2, g.q70 / 30)).mean() > 0.9
    assert not ((g.q20 > 15 * g.q30) | (g.q95 < np.maximum(g.q95 / 2, g.q70 / 30))).mean() > 0.05  # and ordinary flows seldom set it off


def test_assistant_gets_the_reason():
    pytest.importorskip("mcp")
    from mcp.server.mcpserver.exceptions import ToolError

    from farm_reservoirs import mcp_server
    with pytest.raises(ToolError, match="Several gauges match"):
        mcp_server.winter_pumping_outlook("Rhee", 1.0)


def test_live_flow(gauge, monkeypatch):
    d = dt.date(2026, 12, 21)
    flows = {d - dt.timedelta(days=i): 0.1 + 0.01 * i for i in range(14)}
    flows[d - dt.timedelta(days=12)] = 0.001  # too long ago to count
    flows[d + dt.timedelta(days=1)] = 0.0001  # not yet happened
    monkeypatch.setattr(live, "recent_flow", lambda *a: flows)
    r = tool.outlook(gauge.id, 0.24, today=d)
    assert r["lowest_flow_last_ten_days_m3s"] == 0.1 and r["date"] == "2026-12-21" and "stuck" not in r["flow_source"]
    monkeypatch.setattr(live, "recent_flow", lambda *a: dict.fromkeys(flows, 0.3))
    assert "stuck" in tool.outlook(gauge.id, 0.24, today=d)["flow_source"]
    monkeypatch.setattr(live, "recent_flow", lambda *a: {d: 1.0})
    with pytest.raises(tool.NotFound):
        tool.outlook(gauge.id, 0.24, today=d)
