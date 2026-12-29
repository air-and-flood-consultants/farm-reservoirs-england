"""Download daily rain for the five regions of England and Wales from the Met Office (HadUKP), and its map of the regions.

    python scripts/fetch_rain.py --raw <folder>
"""

from __future__ import annotations

import argparse
from pathlib import Path

import requests

BASE = "https://www.metoffice.gov.uk/hadobs/hadukp"
REGIONS = ("SEEP", "SWEP", "CEP", "NWEP", "NEEP")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", type=Path, required=True)
    raw = ap.parse_args().raw / "rain"
    raw.mkdir(parents=True, exist_ok=True)
    files = {f"Had{r}_daily_totals.txt": f"data/daily/Had{r}_daily_totals.txt" for r in REGIONS}
    files |= {f"Had{r}_monthly_totals.txt": f"data/monthly/Had{r}_monthly_totals.txt" for r in REGIONS}
    files["ewp_regions.gif"] = "ewp_regions.gif"
    for name, path in files.items():
        r = requests.get(f"{BASE}/{path}", timeout=120)
        r.raise_for_status()
        (raw / name).write_bytes(r.content)
        print(name, len(r.content), "bytes", flush=True)


if __name__ == "__main__":
    main()
