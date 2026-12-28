"""The questions this tool answers, as plain functions that return plain dictionaries.

``find``     which river gauges are near this place, or carry this name?
``outlook``  for my hands-off flow, on how many days can I still pump this winter, and will that fill the reservoir?
"""

from __future__ import annotations

import calendar
import datetime as dt
import re

import numpy as np

from . import live, tables
from .model import SEASON_LAST, replay, state
from .rain import rain_cases

ML_A_DAY = 86.4
"""One cubic metre a second is 86.4 megalitres (thousand cubic metres) a day."""
NOTE = (
    "Counts days when the daily mean flow at the gauge is above the hands-off flow you gave. Your licence, and any notice from the Environment "
    "Agency, decide whether you may pump: they can use another gauge, another measure, a daily or yearly limit or other dates. It is an outlook "
    "from past winters, not a forecast of rain."
)


CHECK = "That flow is far from what this river usually carries. Check the unit, and that this is the gauge named in the licence."


class NotFound(ValueError):
    """No gauge or place matches, or the date is outside the season."""


def _metres(lat1, lon1, lat2, lon2):
    x = np.radians(lon2 - lon1) * np.cos(np.radians((lat1 + lat2) / 2))
    return 6_371_000 * np.hypot(x, np.radians(lat2 - lat1))


def _brief(r) -> dict:
    return {"gauge": r["id"], "name": r["name"], "river": r.river if isinstance(r.river, str) else None, "lat": r.lat, "lon": r.lon, "complete_winters": int(r.winters),
            "usual_flow_m3s": {"exceeded_20_percent_of_the_year": r.q20, "exceeded_30_percent": r.q30, "exceeded_50_percent": r.q50, "exceeded_70_percent": r.q70, "exceeded_95_percent": r.q95}}


def _postcode(text: str) -> str | None:
    """The sector ("CB22 3") of a postcode or sector, or the district ("CB22"). A sector needs its space, or PE13 would be read as PE1 3."""
    whole = re.fullmatch(r"([A-Za-z]{1,2}\d[A-Za-z\d]?)\s*(\d)[A-Za-z]{2}", text) or re.fullmatch(r"([A-Za-z]{1,2}\d[A-Za-z\d]?)\s+(\d)", text)
    if whole:
        return f"{whole[1].upper()} {whole[2]}"
    return text.upper() if re.fullmatch(r"[A-Za-z]{1,2}\d[A-Za-z\d]?", text) else None


def find(place: str, most: int = 5) -> list[dict]:
    """Gauges by name or river ("Dernford", "River Rhee"), or the nearest ones to a postcode, "CB22", "CB22 3" or a "latitude, longitude"."""
    g, text = tables.gauges(), place.strip()
    at = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)", text)
    code = _postcode(text)
    if at or code:
        if at:
            lat, lon = float(at[1]), float(at[2])
        else:
            s = tables.sectors()
            s = s[s.index == code] if " " in code else s[s.index.str.startswith(code + " ")]
            if s.empty:
                raise NotFound(f"{text} is not a postcode in England that we know.")
            lat, lon = s.lat.mean(), s.lon.mean()
        if not (49.8 < lat < 55.9 and -6.5 < lon < 1.9):
            raise NotFound("That point is outside England.")
        d = _metres(lat, lon, g.lat.to_numpy(), g.lon.to_numpy())
        if d.min() > 60_000:
            raise NotFound("There is no gauge with a long record within 60 km.")
        return [_brief(g.iloc[i]) | {"km_away": round(float(d[i]) / 1000, 1)} for i in np.argsort(d)[:most]]
    if text in g.index:
        return [_brief(g.loc[text])]
    words = [w for w in re.split(r"\W+", text.lower()) if w and w != "river"]
    hay = (g["name"].fillna("") + " " + g.river.fillna("")).str.lower()
    hit = g[[bool(words) and all(w in h for w in words) for h in hay]]
    if hit.empty:
        raise NotFound(f"No gauge with a long record is called {text!r}. Try the river's name, a postcode, or a latitude and longitude.")
    return [_brief(r) for _, r in hit.head(most * 4).iterrows()]


def position(day: dt.date) -> int:
    """Where a date sits in the winter tables: 30 September is 0, 31 March is 182. 29 February counts as 28 February."""
    if day.month == 2 and day.day == 29:
        day = day.replace(day=28)
    year = day.year if day.month >= 9 else day.year - 1
    n = (day - dt.date(year, 9, 30)).days
    if day.month in (3, 4, 5, 6, 7, 8) and calendar.isleap(day.year):
        n -= 1
    if not 1 <= n <= SEASON_LAST - 7:
        raise NotFound("This works from 1 October to 24 March, for a season that ends on 31 March.")
    return n


def _date(today: dt.date, n: int) -> dt.date:
    """The date at a position in the winter that ``today`` belongs to."""
    year = today.year if today.month >= 9 else today.year - 1
    d = dt.date(year, 9, 30) + dt.timedelta(days=n)
    return d + dt.timedelta(days=1) if calendar.isleap(year + 1) and d >= dt.date(year + 1, 2, 29) else d


def _volume(log_flow, hands_off, pump):
    """Thousand m3 (Ml) pumped over the days ahead: up to ``pump`` Ml a day, and never more than the river has above the hands-off flow."""
    spare = np.maximum(np.exp(log_flow) - hands_off, 0) * ML_A_DAY
    return np.minimum(spare, pump).sum(-1)


def _spread(x, digits=0):
    q = np.quantile(x, [0.1, 0.5, 0.9])
    f = (lambda v: int(float(v) + 0.5)) if digits == 0 else (lambda v: round(float(v), digits))
    return {"middle": f(q[1]), "likely_range": [f(q[0]), f(q[2])]}


def outlook(gauge: str, hands_off: float, unit: str = "m3s", pump_m3_a_day: float | None = None, need_m3: float | None = None, today: dt.date | None = None, flow_now: float | None = None) -> dict:
    """Days left to pump before 31 March, against a usual winter, and the chance of filling the reservoir.

    ``hands_off`` is the flow in the licence below which pumping stops, in m3/s ("m3s") or megalitres a day ("mld"). ``flow_now`` is the lowest
    daily flow of the last ten days in the same unit; without it the tool asks the Environment Agency's service.
    """
    g = tables.gauges()
    if gauge not in g.index:
        hits = find(gauge)
        if len(hits) > 1:
            raise NotFound("Several gauges match. Give one of these numbers: " + "; ".join(f"{h['gauge']} ({h['name']}, {h['river'] or 'river not named'})" for h in hits[:8]))
        gauge = hits[0]["gauge"]
    if unit not in ("m3s", "mld"):
        raise ValueError("unit must be m3s or mld")
    to_m3s = 1 / ML_A_DAY if unit == "mld" else 1.0
    h = float(hands_off) * to_m3s
    if not 0 < h < 1e4:
        raise ValueError("The hands-off flow must be more than zero.")
    if (pump_m3_a_day is None) != (need_m3 is None) or (pump_m3_a_day is not None and (pump_m3_a_day <= 0 or need_m3 <= 0)):
        raise ValueError("Give both the pump rate (m3 a day) and the volume still needed (m3), each more than zero.")
    today = today or dt.date.today()
    row, r = g.index.get_loc(gauge), g.loc[gauge]
    day, source = position(today), "given by you"
    if flow_now is None:
        try:
            got = {d: v for d, v in live.recent_flow(gauge, today).items() if d <= today}
        except (OSError, ValueError, KeyError) as e:
            raise NotFound(f"The Environment Agency's service did not answer ({type(e).__name__}). Give the lowest daily flow of the last ten days yourself.") from None
        if len(got) < 5:
            raise NotFound("The service has fewer than five daily flows for the last two weeks at this gauge. Give the lowest daily flow of the last ten days yourself.")
        last = max(got)
        now = min(v for d, v in got.items() if (last - d).days < 10)
        day, source = position(last), f"Environment Agency, daily flows to {last.day} {last:%B %Y}"
        if len({round(v, 4) for v in got.values()}) <= 3:
            source += "; the gauge has shown no more than three different flows in two weeks, so it may be stuck or below a dam: look at the river"
    else:
        now = float(flow_now) * to_m3s
    now = max(now, tables.FLOOR)
    past, first = tables.winters(row)
    keep, fade = r.keep, r.fade
    ok = np.isfinite(past).all(1)
    years = first + np.flatnonzero(ok)
    past = past[ok]
    ahead, usual = replay(past, np.log(now), day, keep, fade), past[:, day + 1 : SEASON_LAST + 1]
    left = SEASON_LAST - day
    days, days_usual = (ahead > np.log(h)).sum(1), (usual > np.log(h)).sum(1)
    start = state(past, day)
    lower = int((start < np.log(now)).sum())
    out = {
        **_brief(r), "date": _date(today, day).isoformat(),
        "hands_off_flow_m3s": round(h, 4), "hands_off_flow_ml_a_day": round(h * ML_A_DAY, 1), "lowest_flow_last_ten_days_m3s": round(now, 4), "flow_source": source,
        "days_left_to_31_march": left, "days_above_hands_off": _spread(days), "in_a_usual_winter": _spread(days_usual),
        "chance_of_no_day_at_all": round(float((days == 0).mean()), 2),
        "river_now": f"lower than on this date in {len(past) - lower} of {len(past)} past winters", "winters_that_started_this_low": [int(y) for y, s in zip(years, start) if s <= np.log(now)],
        "how_sure": _how_sure(r, lower / len(past), day), "note": NOTE,
        "if_the_rest_of_the_winter_is": rain_cases(gauge, r.kind, ahead, years, day, _date(today, day + 1), np.log(h)),
    }
    if np.quantile(days_usual, 0.9) == 0 or h > 15 * r.q30 or h < max(r.q95 / 2, r.q70 / 30):  # megalitres a day are 86 times cubic metres a second
        out["check"] = CHECK
    if pump_m3_a_day is not None:
        v, u = (_volume(x, h, pump_m3_a_day / 1000) * 1000 for x in (ahead, usual))
        out["reservoir"] = {
            "still_needed_m3": need_m3, "pump_m3_a_day": pump_m3_a_day, "days_needed_at_full_rate": int(np.ceil(need_m3 / pump_m3_a_day)),
            "chance_of_filling": round(float((v >= need_m3).mean()), 2), "chance_in_a_usual_winter": round(float((u >= need_m3).mean()), 2),
            "share_filled": {"middle": round(float(min(1, np.median(v) / need_m3)), 2), "poor_winter": round(float(min(1, np.quantile(v, 0.1) / need_m3)), 2)},
        }
    return out


def _how_sure(r, rank, day):
    m = tables.metrics()
    parts = [f"On this kind of river ({'slow' if r.kind < 3 else 'fast' if r.kind > 6 else 'in between'}) the outlook was "
             f"{m['slow_rivers' if r.kind < 3 else 'fast_rivers' if r.kind > 6 else 'middle_rivers']['better_by']:.0%} closer than the usual winter, in twelve winters it had not seen. "
             f"It leaned to the gloomy side: what it called an even chance happened {m['chance_said_and_seen'][2]['seen']:.0%} of the time."]
    if rank <= 1 / 3:
        very = rank <= 0.1
        d, r_ = m["very_dry_start" if very else "dry_start"], m["likely_range"]["very_dry_start" if very else "dry_start"]
        parts.append(f"After a start {'as low as this' if very else 'in the lowest third, like this one,'} it was {d['better_by']:.0%} closer (range {d['range'][0]:.0%} to {d['range'][1]:.0%}), and when it was wrong it was mostly too gloomy: "
                     f"the winter gave more days than the likely range {r_['more_days_than_it']:.0%} of the time, and fewer {r_['fewer_days_than_it']:.0%}.")
    if not 32 <= day <= 124:
        parts.append("It was tested for dates from 1 November to 1 February, not for this one.")
    return " ".join(parts)
