"""What if the rest of the winter is dry? Days above the hands-off flow at about 60, 80 and 100% of usual rain.

A line is shown only where it passed the test for questions like this one: the same rain region, kind of river, time of the winter and size of
hands-off flow (data/rain_tests.json). Elsewhere the answer is the reason why not. scripts/outlook.js writes the same sentences on the page.
"""

from __future__ import annotations

import datetime as dt

import numpy as np

from . import tables
from .model import SEASON_LAST, rain_case, rain_share, weighted_quantile

FIRST_DAY, LAST_DAY = 32, 124
"""1 November and 1 February, the first and last start dates in the test."""
CASES = {"100": (1.0, "as wet as usual, with about 100% of usual rain"), "80": (0.8, "dry, with about 80% of usual rain"), "60": (0.6, "very dry, with about 60% of usual rain")}
KINDS = {"slow": "slow rivers like this one", "middle": "rivers like this one, neither slow nor fast", "fast": "fast rivers like this one"}
_NOT = "In the {region} it was not clearly better than the outlook above "
WHY_NOT = {
    "date": "The rain cases were tested for dates from 1 November to 1 February, not for this one.",
    "flow": "The rain cases were not tested at a hands-off flow this high or this low for the river.",
    "few winters": "Of the twelve winters in our test, {winters} had that much rain in the {region}, too few to test it.",
    "few on this date": "Of the twelve winters in our test, {winters_on_date} had that much rain from about {date} on in the {region}, too few to test it.",
    "not better": _NOT + "in the {n} test winters that had that much rain.",
    "not steady": "In the {region} its gain in the test went away when a setting was changed a little.",
    "not on this kind": _NOT + "on {kind}.",
    "not on this date": _NOT + "for questions asked around {date}.",
    "not at this flow": _NOT + "at a hands-off flow like yours.",
    "not at this date and flow": _NOT + "for questions asked around {date} at a hands-off flow like yours.",
}
SHOWN = (
    "(some {mm} mm in the {region}): {middle} of the {left} days above your hands-off flow (likely {low} to {high}). In the {winters_on_date} test winters that had that much rain, asked around {date} at a "
    "hands-off flow like yours, the middle number was {line} days from what happened on average, and that of the outlook above {outlook}."
)
NONE = "No rain line passed our test for a question like this one, so there is only the outlook above. It counts every past winter alike, wet or dry. "
NOT_THEIRS = (
    "These are not the Environment Agency's cases. Its 60, 80 and 100 per cent are for the whole winter, November to March. Ours are for the rest of the winter, from {since} to 31 March. "
    "Usual rain is the average since the winter of 1990/91. Nobody knows which case will come, and we give no chance for any."
)
HINDSIGHT = " The test knew afterwards how much it had rained, so it does not say how well anybody can know the rain."
NEAR = " This gauge is within 10 km of the line between two of the Met Office's rain regions, so the rain of the {name} may not be the rain of this river."


def _long(d: dt.date) -> str:
    return f"{d.day} {d:%B %Y}"


def flow_band(tested: list[float], hands_off: float) -> int | None:
    """Which of the tested flows (logs, highest first) is nearest. None if it is outside them by more than half the step to the next one."""
    if hands_off > tested[0] + (tested[0] - tested[1]) / 2 + 1e-9 or hands_off < tested[-1] - (tested[-2] - tested[-1]) / 2 - 1e-9:
        return None
    return min(range(len(tested)), key=lambda i: round(abs(tested[i] - hands_off), 9))


def rain_cases(gauge: str, kind: int, ahead: np.ndarray, years: np.ndarray, day: int, since: dt.date, log_hands_off: float) -> dict:
    """The three cases for one gauge. ``ahead`` holds the replayed winters of the outlook and ``years`` the years they began in."""
    t, where, g = tables.rain_tests(), tables.regions().loc[gauge], tables.gauges().loc[gauge]
    name, tested, show = t["names"][where.region], t["tests"][where.region], t["show"][where.region]
    speed = "slow" if kind < 3 else "fast" if kind > 6 else "middle"
    s = t["settings"][speed]
    date = min(t["dates"], key=lambda d: abs(t["dates"][d] - day))
    band = flow_band([float(np.log(g[q])) for q in t["flows"]], log_hands_off)
    fell, first = tables.rain(where.region)
    usual_mm = float(fell[:, day + 1 : SEASON_LAST + 1].sum(1).mean())
    share = rain_share(fell, day)[years - first]
    out = []
    for key, (case, words) in CASES.items():
        start, m, row = f"If the rest of the winter is {words}", tested[key], {"percent_of_usual_rain": int(key), "shown": False}
        answer = "date" if not FIRST_DAY <= day <= LAST_DAY else "flow" if band is None else show[key][date][t["flows"][band]][speed]
        some = lambda n: "none" if n == 0 else f"only {n}"  # noqa: E731
        if answer != "yes":
            why = WHY_NOT[answer].format(region=name, n=m["winters"], winters=some(m["winters"]), winters_on_date=some(m["winters_by_date"][date]), date=date, kind=KINDS[speed])
            row["text"] = f"{start}: not shown. {why}"
        else:
            x, w = rain_case(ahead, share, case, s["pull"], s["lag"], s["width"])
            lo, mid, hi = (int(v + 0.5) for v in weighted_quantile((x > log_hands_off).sum(1), w, [0.1, 0.5, 0.9]))
            mm = int(usual_mm * case / 10 + 0.5) * 10
            line, outlook = m["by_date_and_flow"][date][t["flows"][band]]
            row |= {"shown": True, "rain_mm": mm, "days_above_hands_off": {"middle": mid, "likely_range": [lo, hi]}, "days_from_what_happened_in_the_test": {"this_line": line, "outlook": outlook},
                    "text": f"{start} " + SHOWN.format(mm=mm, region=name, middle=mid, left=SEASON_LAST - day, low=lo, high=hi, winters_on_date=m["winters_by_date"][date], date=date, line=f"{line:.1f}", outlook=f"{outlook:.1f}")}
        out.append(row)
    any_shown = any(c["shown"] for c in out)
    note = ("" if any_shown else NONE) + NOT_THEIRS.format(since=_long(since)) + (HINDSIGHT + (NEAR.format(name=name) if where.km_to_line < 10 else "") if any_shown else "")
    return {"rain_region": name, "cases": out, "note": note}
