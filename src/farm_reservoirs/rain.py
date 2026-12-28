"""What if the rest of the winter is dry? Days above the hands-off flow at about 60, 80 and 100% of usual rain.

Each case is shown only in the rain regions where it passed the test (data/rain_tests.json). Elsewhere the answer is the reason why not.
scripts/outlook.js writes the same sentences on the page.
"""

from __future__ import annotations

import datetime as dt

import numpy as np

from . import tables
from .model import SEASON_LAST, rain_case, rain_share, weighted_quantile

FIRST_DAY, LAST_DAY = 32, 124
"""1 November and 1 February, the first and last start dates in the test."""
CASES = {"100": (1.0, "as wet as usual, with about 100% of usual rain"), "80": (0.8, "dry, with about 80% of usual rain"), "60": (0.6, "very dry, with about 60% of usual rain")}
NOT_THEIRS = (
    "These are not the Environment Agency's cases. Its 60, 80 and 100 per cent are for the whole winter, November to March. Ours are for the rest of the winter, from {since} to 31 March. "
    "Usual rain is the average since the winter of 1990/91. Nobody knows which case will come, and we give no chance for any."
)
HINDSIGHT = " The test knew afterwards how much it had rained, so it does not say how well anybody can know the rain."
NEAR = " This gauge is within 10 km of the line between two of the Met Office's rain regions, so the rain of the {name} may not be the rain of this river."


def _long(d: dt.date) -> str:
    return f"{d.day} {d:%B %Y}"


def _winters(n: int) -> str:
    return "none" if n == 0 else f"only {n}"


def rain_cases(gauge: str, kind: int, ahead: np.ndarray, years: np.ndarray, day: int, since: dt.date, log_hands_off: float) -> dict:
    """The three cases for one gauge. ``ahead`` holds the replayed winters of the outlook and ``years`` the years they began in."""
    t, where = tables.rain_tests(), tables.regions().loc[gauge]
    name, tested, show = t["names"][where.region], t["tests"][where.region], t["show"][where.region]
    s = t["settings"]["slow" if kind < 3 else "fast" if kind > 6 else "middle"]
    fell, first = tables.rain(where.region)
    usual_mm = float(fell[:, day + 1 : SEASON_LAST + 1].sum(1).mean())
    share = rain_share(fell, day)[years - first]
    left, out = SEASON_LAST - day, []
    for key, (case, words) in CASES.items():
        start = f"If the rest of the winter is {words}"
        m, row = tested[key], {"percent_of_usual_rain": int(key), "shown": False}
        if not FIRST_DAY <= day <= LAST_DAY:
            row["text"] = f"{start}: not shown. The rain cases were tested for dates from 1 November to 1 February, not for this one."
        elif show[key] == "few winters":
            row["text"] = f"{start}: not shown. Of the twelve winters in our test, {_winters(m['winters'])} had that much rain in the {name}, too few to test it."
        elif show[key] == "not better":
            row["text"] = f"{start}: not shown. In the {name} it was not clearly better than the outlook above in the {m['winters']} test winters that had that much rain."
        elif show[key] == "not steady":
            row["text"] = f"{start}: not shown. In the {name} its gain in the test went away when a setting was changed a little."
        else:
            x, w = rain_case(ahead, share, case, s["pull"], s["lag"], s["width"])
            lo, mid, hi = (int(v + 0.5) for v in weighted_quantile((x > log_hands_off).sum(1), w, [0.1, 0.5, 0.9]))
            mm = int(usual_mm * case / 10 + 0.5) * 10
            row |= {"shown": True, "rain_mm": mm, "days_above_hands_off": {"middle": mid, "likely_range": [lo, hi]},
                    "text": f"{start} (some {mm} mm in the {name}): {mid} of the {left} days above your hands-off flow (likely {lo} to {hi}). In the {m['winters']} test winters that had that much rain "
                            f"it was {m['method']:.1f} days out on average, the outlook above {m['outlook']:.1f}."}
        out.append(row)
    r = {"rain_region": name, "cases": out, "note": NOT_THEIRS.format(since=_long(since))}
    if any(c["shown"] for c in out):
        r["note"] += HINDSIGHT + (NEAR.format(name=name) if where.km_to_line < 10 else "")
    return r
