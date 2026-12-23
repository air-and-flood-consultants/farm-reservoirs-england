"""How many days this winter will the river be above a hands-off flow?

Every past winter on record is played again from today's date. Each one starts from the river as it was then, so it is moved up or down
to start from the river as it is now, and the difference fades as the days go by. A chalk stream forgets slowly, a clay river fast: that
is ``keep`` and ``fade``, learnt for each river from past winters. The simple method is the same without the move: what usually happens.
"""

from __future__ import annotations

import numpy as np

DAYS = 183
"""30 September to 31 March without 29 February, so every winter has the same length."""
SEASON_FIRST, SEASON_LAST = 32, 182
"""Positions of 1 November and 31 March; 30 September is position 0."""
RECENT = 10
"""The state of the river is its lowest daily flow in the last ten days: rain that has already run off does not count."""
KEEP = (0.0, 0.25, 0.5, 0.75, 1.0)
FADE = (5, 10, 20, 40, 80, 160)


def state(log_flow: np.ndarray, day: int) -> np.ndarray:
    """Log of the lowest daily flow in the ten days up to and including ``day``, for each winter (rows)."""
    return np.min(log_flow[..., max(0, day - RECENT + 1) : day + 1], axis=-1)


def replay(past: np.ndarray, now: float, day: int, keep: float, fade: float) -> np.ndarray:
    """Log flow for each day after ``day`` until 31 March, one row for each past winter, moved to start from ``now``."""
    ahead = past[:, day + 1 : SEASON_LAST + 1]
    k = np.arange(1, ahead.shape[1] + 1)
    return ahead + keep * np.exp(-k / fade)[None, :] * (now - state(past, day))[:, None]


def crps(ensemble: np.ndarray, truth: float) -> float:
    """How far a set of outcomes is from what happened, in days. Lower is better; it rewards being both right and definite."""
    e = np.sort(np.asarray(ensemble, float))
    m = len(e)
    spread = 2 * np.sum((2 * np.arange(1, m + 1) - m - 1) * e) / (m * (m - 1))
    return float(np.mean(np.abs(e - truth)) - 0.5 * spread)
