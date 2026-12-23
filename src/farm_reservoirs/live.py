"""Today's river, from the Environment Agency's Hydrology service. Nothing about the user is sent, only the number of the gauge."""

from __future__ import annotations

import datetime as dt
import json
import urllib.request

API = "https://environment.data.gov.uk/hydrology/id/measures/{}-flow-m-86400-m3s-qualified/readings.json?_view=min&min-date={}"


def recent_flow(gauge: str, today: dt.date, days: int = 14, timeout: float = 30) -> dict[dt.date, float]:
    """Daily mean flow in m3/s for the last days, by date. Raises OSError when the service does not answer."""
    url = API.format(gauge, today - dt.timedelta(days=days))
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "farm-reservoirs-england"}), timeout=timeout) as r:
        items = json.load(r)["items"]
    return {dt.date.fromisoformat(i["date"]): float(i["value"]) for i in items if i.get("value") is not None}
