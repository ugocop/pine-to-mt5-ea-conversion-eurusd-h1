"""True range, Wilder RMA and EMA as explicit forward loops.

Pine v6 reference (the pseudo-code printed for ta.ema, ta.rma and ta.atr)
matches the formulas in the spec, so these loops follow that reference:

- ta.ema: alpha = 2 / (length + 1); first value is the source (previous is na).
- ta.rma: alpha = 1 / length; seed is the SMA of the first `length` values,
  then alpha * src + (1 - alpha) * previous.
- ta.atr: RMA of true range. True range on bar 0 is high - low; after that
  max(high-low, abs(high-close[1]), abs(low-close[1])).
"""

from __future__ import annotations

import math

import numpy as np


def is_na(value) -> bool:
    if value is None:
        return True
    try:
        return bool(math.isnan(value))
    except TypeError:
        return False


def true_range(high: np.ndarray, low: np.ndarray, close: np.ndarray) -> np.ndarray:
    """Pine ta.tr / the true-range line inside ta.atr. Explicit bar loop."""
    n = len(close)
    out = np.empty(n, dtype=np.float64)
    if n == 0:
        return out
    out[0] = high[0] - low[0]
    for i in range(1, n):
        prev_close = close[i - 1]
        out[i] = max(
            high[i] - low[i],
            abs(high[i] - prev_close),
            abs(low[i] - prev_close),
        )
    return out


def rma(values: np.ndarray, length: int) -> np.ndarray:
    """Wilder RMA. Undefined (nan) until index length-1, where it is the SMA seed.

    This is Pine ta.rma, not an SMA. MT5 iATR is an SMA of true range and is
    not this function.
    """
    if length <= 0:
        raise ValueError("rma length must be > 0")
    n = len(values)
    out = np.full(n, np.nan, dtype=np.float64)
    if n < length:
        return out
    seed = float(np.mean(values[:length]))
    out[length - 1] = seed
    acc = seed
    for i in range(length, n):
        acc = (acc * (length - 1) + float(values[i])) / length
        out[i] = acc
    return out


def ema(values: np.ndarray, length: int) -> np.ndarray:
    """Pine ta.ema. EMA[0] = source[0]; alpha = 2 / (length + 1)."""
    if length <= 0:
        raise ValueError("ema length must be > 0")
    n = len(values)
    out = np.empty(n, dtype=np.float64)
    if n == 0:
        return out
    alpha = 2.0 / (length + 1.0)
    out[0] = float(values[0])
    for i in range(1, n):
        out[i] = alpha * float(values[i]) + (1.0 - alpha) * out[i - 1]
    return out


def atr(high: np.ndarray, low: np.ndarray, close: np.ndarray, length: int) -> np.ndarray:
    """Pine ta.atr: Wilder RMA of true range."""
    return rma(true_range(high, low, close), length)
