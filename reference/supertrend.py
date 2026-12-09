"""Pine ta.supertrend, transcribed from the v6 reference pseudo-code.

Comparisons with na are false. nz(na) = 0. Direction -1 is up-trend and
+1 is down-trend (Pine's convention). The ATR inside the function is
ta.atr(atrPeriod), i.e. the Wilder RMA of true range, not an SMA.
"""

from __future__ import annotations

import numpy as np

from reference.indicators import atr, is_na


def _gt(a, b) -> bool:
    if is_na(a) or is_na(b):
        return False
    return a > b


def _lt(a, b) -> bool:
    if is_na(a) or is_na(b):
        return False
    return a < b


def _eq(a, b) -> bool:
    if is_na(a) or is_na(b):
        return False
    return a == b


def _nz(value, replacement: float = 0.0) -> float:
    if is_na(value):
        return replacement
    return float(value)


def supertrend(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    factor: float,
    atr_period: int,
):
    """Return (st_line, st_dir) following pine_supertrend in the v6 reference.

    st_line is nan where the reference leaves the line as na. st_dir is
    always +1 or -1 because the reference assigns a direction on every bar
    (it forces +1 while atr[1] is na).
    """
    n = len(close)
    st_line = np.full(n, np.nan, dtype=np.float64)
    st_dir = np.empty(n, dtype=np.int64)
    if n == 0:
        return st_line, st_dir

    atr_values = atr(high, low, close, atr_period)
    final_lower: list = [None] * n
    final_upper: list = [None] * n
    line_values: list = [None] * n

    for i in range(n):
        src = (float(high[i]) + float(low[i])) / 2.0
        atr_i = atr_values[i]
        if is_na(atr_i):
            upper_raw = None
            lower_raw = None
        else:
            upper_raw = src + factor * float(atr_i)
            lower_raw = src - factor * float(atr_i)

        if i == 0:
            prev_lower = 0.0  # nz(na)
            prev_upper = 0.0
            prev_st = None
            atr_prev = None
            close_prev = None
        else:
            prev_lower = _nz(final_lower[i - 1])
            prev_upper = _nz(final_upper[i - 1])
            prev_st = line_values[i - 1]
            atr_prev = None if is_na(atr_values[i - 1]) else float(atr_values[i - 1])
            close_prev = float(close[i - 1])

        # lowerBand := lowerBand > prevLowerBand or close[1] < prevLowerBand ? lowerBand : prevLowerBand
        if _gt(lower_raw, prev_lower) or _lt(close_prev, prev_lower):
            lower = lower_raw
        else:
            lower = prev_lower
        # upperBand := upperBand < prevUpperBand or close[1] > prevUpperBand ? upperBand : prevUpperBand
        if _lt(upper_raw, prev_upper) or _gt(close_prev, prev_upper):
            upper = upper_raw
        else:
            upper = prev_upper

        if is_na(atr_prev):
            direction = 1
        elif _eq(prev_st, prev_upper):
            direction = -1 if _gt(close[i], upper) else 1
        else:
            direction = 1 if _lt(close[i], lower) else -1

        line = lower if direction == -1 else upper
        final_lower[i] = lower
        final_upper[i] = upper
        line_values[i] = line
        st_dir[i] = direction
        st_line[i] = np.nan if is_na(line) else float(line)

    return st_line, st_dir
