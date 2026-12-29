"""The two small tables in data/: gauges, and their winters."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

FLOOR, STEP = 0.001, 0.005


def _data() -> Path:
    here = Path(__file__).resolve().parent
    return here / "data" if (here / "data").is_dir() else here.parents[1] / "data"


@lru_cache(maxsize=1)
def gauges() -> pd.DataFrame:
    g = pd.read_csv(_data() / "gauges.csv").merge(pd.read_csv(_data() / "settings.csv"), on="id", how="left", validate="one_to_one")
    return g.set_index("id", drop=False)


@lru_cache(maxsize=1)
def sectors() -> pd.DataFrame:
    """The middle of each postcode sector in England, for example "CB22 5"."""
    return pd.read_csv(_data() / "sectors.csv.gz").set_index("sector")


@lru_cache(maxsize=1)
def metrics() -> dict:
    """How well the outlook did in the test."""
    return json.loads((_data() / "tests.json").read_text())


@lru_cache(maxsize=1)
def _packed():
    z = np.load(_data() / "winters.npz")
    return z["delta"], int(z["first"])


@lru_cache(maxsize=1)
def regions() -> pd.DataFrame:
    """The Met Office rain region of each gauge, and its distance from the nearest line between two regions."""
    return pd.read_csv(_data() / "regions.csv").set_index("id")


@lru_cache(maxsize=1)
def _rain():
    z = np.load(_data() / "rain.npz")
    return z["hundredths"], [str(r) for r in z["regions"]], int(z["first"])


def rain(region: str) -> tuple[np.ndarray, int]:
    """Daily rain in mm from 30 September to 31 March for one region, a row for each past winter, and the year the first one starts in."""
    a, names, first = _rain()
    return a[names.index(region)] / 100, first


@lru_cache(maxsize=1)
def rain_tests() -> dict:
    """Settings of the three rain cases, their test, and in which regions each one may be shown."""
    return json.loads((_data() / "rain_tests.json").read_text())


def winters(row: int) -> tuple[np.ndarray, int]:
    """Log of daily flow in m3/s for one gauge: a row for each winter, missing days as nan, and the year the first winter starts in."""
    delta, first = _packed()
    code = np.cumsum(delta[row], axis=1, dtype=np.uint16)
    return np.where(code > 0, (code.astype(float) - 1) * STEP + np.log(FLOOR), np.nan), first
