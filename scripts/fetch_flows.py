"""Download daily mean river flow for England's gauges from the Environment Agency's Hydrology service.

    python scripts/fetch_flows.py --raw <folder>

One request at a time, as the service asks. Files that are there already are kept, so it can be stopped and started again.
"""

from __future__ import annotations

import argparse
import gzip
import json
import time
from pathlib import Path

import requests

API = "https://environment.data.gov.uk/hydrology"
SINCE = "1990-10-01"


def get(session, url, **params):
    for wait in (5, 20, 60, 180, None):
        try:
            r = session.get(url, params=params, timeout=180)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as e:
            if wait is None:
                raise
            print(f"  {type(e).__name__}, trying again in {wait} s", flush=True)
            time.sleep(wait)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", type=Path, required=True)
    raw = ap.parse_args().raw / "rivers"
    (raw / "flow").mkdir(parents=True, exist_ok=True)
    s = requests.Session()
    stations = get(s, f"{API}/id/stations.json", observedProperty="waterFlow", _limit=5000)["items"]
    (raw / "stations.json").write_text(json.dumps(stations))
    todo = []
    for st in stations:
        status = st.get("status") or [{}]
        status = status[0] if isinstance(status, list) else status
        daily = [m["@id"].rsplit("/", 1)[-1] for m in st.get("measures", []) if m["@id"].endswith("-flow-m-86400-m3s-qualified")]
        if status.get("label") == "Active" and daily:
            todo.append((st["notation"], daily[0]))
    print(f"{len(stations)} flow stations, {len(todo)} open ones with a daily mean", flush=True)
    for i, (sid, measure) in enumerate(todo, 1):
        out = raw / "flow" / f"{sid}.csv.gz"
        if out.exists():
            continue
        got = get(s, f"{API}/id/measures/{measure}/readings.json", **{"_view": "min", "_limit": 30000, "min-date": SINCE})
        rows = [f"{r['date']},{r['value']},{r.get('quality', '')}" for r in (got or {}).get("items", []) if r.get("value") is not None]
        with gzip.open(out, "wt") as f:
            f.write("date,flow,quality\n" + "\n".join(rows) + "\n")
        if i % 25 == 0:
            print(f"{i} of {len(todo)}", flush=True)
    print("done", flush=True)


if __name__ == "__main__":
    main()
