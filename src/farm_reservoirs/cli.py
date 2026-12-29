"""Command line: farm-reservoirs find | outlook"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys

from . import __version__
from .tool import NotFound, find, outlook


def _days(x):
    return f"{x['middle']} (likely {x['likely_range'][0]} to {x['likely_range'][1]})"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="farm-reservoirs", description="Will the river let a farm reservoir fill this winter? From open river data.")
    ap.add_argument("--version", action="version", version=__version__)
    ap.add_argument("--json", action="store_true", help="print the full answer as JSON")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("find", help="river gauges near a postcode or a latitude and longitude, or by name")
    f.add_argument("place", help='for example "CB22 3AB", "CB22", "52.14,0.15" or "Rhee"')
    o = sub.add_parser("outlook", help="days left to pump this winter at your hands-off flow")
    o.add_argument("gauge", help="the gauge's number from `find`, or its name if only one matches")
    o.add_argument("--hands-off", type=float, required=True, help="the flow in your licence below which pumping stops")
    o.add_argument("--unit", choices=("m3s", "mld"), default="m3s", help="m3s: cubic metres a second. mld: megalitres a day")
    o.add_argument("--pump", type=float, help="how much you can pump, m3 a day")
    o.add_argument("--need", type=float, help="how much the reservoir still needs, m3")
    o.add_argument("--flow", type=float, help="lowest daily flow of the last ten days, in the same unit; without it the Environment Agency's service is asked")
    o.add_argument("--date", type=dt.date.fromisoformat, help="another date, as 2026-12-21 (with --flow)")
    a = ap.parse_args(argv)
    try:
        r = find(a.place) if a.cmd == "find" else outlook(a.gauge, a.hands_off, a.unit, a.pump, a.need, a.date, a.flow)
    except (NotFound, ValueError) as e:
        print(e, file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(r, indent=2, ensure_ascii=False))
        return 0
    if a.cmd == "find":
        for x in r:
            away = f", {x['km_away']} km away" if "km_away" in x else ""
            u = x["usual_flow_m3s"]
            print(f"{x['gauge']}  {x['name']}, {x['river'] or 'river not named'}{away}. Above {u['exceeded_30_percent']} m3/s for 30% of the year, above {u['exceeded_50_percent']} for half of it.")
        print("Your licence names the gauge that counts. It may not be the nearest one.")
        return 0
    print(f"{r['name']}, {r['river'] or 'river not named'}, {r['date']}. Hands-off flow {r['hands_off_flow_m3s']} m3/s ({r['hands_off_flow_ml_a_day']} Ml a day).")
    print(f"Lowest daily flow of the last ten days: {r['lowest_flow_last_ten_days_m3s']} m3/s ({r['flow_source']}), {r['river_now']}.")
    print(f"Days above your hands-off flow in the {r['days_left_to_31_march']} days to 31 March: {_days(r['days_above_hands_off'])}. In a usual winter: {_days(r['in_a_usual_winter'])}.")
    if "check" in r:
        print("CHECK: " + r["check"])
    if "reservoir" in r:
        v = r["reservoir"]
        print(f"Chance of pumping the {v['still_needed_m3']:,.0f} m3 you still need at {v['pump_m3_a_day']:,.0f} m3 a day: {v['chance_of_filling']:.0%}. In a usual winter: {v['chance_in_a_usual_winter']:.0%}.")
        print(f"Middle outcome: {v['share_filled']['middle']:.0%} of it. One winter in ten: {v['share_filled']['poor_winter']:.0%} or less.")
    for c in r["if_the_rest_of_the_winter_is"]["cases"]:
        print(c["text"])
    print(r["if_the_rest_of_the_winter_is"]["note"])
    print(r["how_sure"])
    print(r["note"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
