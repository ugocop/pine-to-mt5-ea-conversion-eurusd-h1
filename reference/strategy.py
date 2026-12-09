"""Flips, EMA filter, stop and target, and the signal log.

A flip before warmup_bars is status `warmup`. After that, a disabled side is
`side_disabled`, a flip on the wrong side of the EMA is `filtered_ema`, and
a flip that passes both checks is `traded`. Signals use only bars 0..i.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import numpy as np

from reference.config import Config
from reference.data import Bars
from reference.indicators import atr, ema, is_na
from reference.supertrend import supertrend


@dataclass
class SignalRow:
    time: datetime
    bar_index: int
    kind: str
    close: float
    ema: float
    atr14: float
    st_dir: int
    status: str


@dataclass
class Frame:
    ema: np.ndarray
    atr14: np.ndarray
    atr_st: np.ndarray
    st_line: np.ndarray
    st_dir: np.ndarray
    flip: np.ndarray  # 1 up, -1 down, 0 none
    signal: np.ndarray  # 1 long, -1 short, 0 none (after filter, warmup, allow)
    sl: np.ndarray
    tp: np.ndarray
    signals: list[SignalRow]


def flip_from_direction(st_dir: np.ndarray) -> np.ndarray:
    """flip_up = 1, flip_down = -1, otherwise 0. Bar 0 has no previous direction."""
    n = len(st_dir)
    flip = np.zeros(n, dtype=np.int64)
    for i in range(1, n):
        cur = int(st_dir[i])
        prev = int(st_dir[i - 1])
        if cur == -1 and prev == 1:
            flip[i] = 1
        elif cur == 1 and prev == -1:
            flip[i] = -1
    return flip


def status_for_flip(
    flip: int,
    bar_index: int,
    close: float,
    ema_value: float,
    config: Config,
) -> str | None:
    """Return the signal-log status for a flip, or None when the bar is not a flip."""
    if flip == 0:
        return None
    if bar_index < config.warmup_bars:
        return "warmup"
    if flip == 1:
        if not config.allow_long:
            return "side_disabled"
        if is_na(ema_value) or not (close > ema_value):
            return "filtered_ema"
        return "traded"
    if not config.allow_short:
        return "side_disabled"
    if is_na(ema_value) or not (close < ema_value):
        return "filtered_ema"
    return "traded"


def sl_tp_for_signal(side: int, close: float, atr14: float, config: Config) -> tuple[float, float]:
    """Fixed stop and target from the signal-bar close and ATR14. side is +1 or -1."""
    risk_dist = config.sl_atr * atr14
    if side == 1:
        return close - risk_dist, close + config.rr * risk_dist
    return close + risk_dist, close - config.rr * risk_dist


def build_frame(bars: Bars, config: Config) -> Frame:
    """Indicators and signals for every bar. Explicit loops, no lookahead."""
    close = bars.close
    ema_values = ema(close, config.ema_len)
    atr14 = atr(bars.high, bars.low, close, config.atr_len)
    atr_st = atr(bars.high, bars.low, close, config.st_period)
    st_line, st_dir = supertrend(
        bars.high, bars.low, close, config.st_factor, config.st_period
    )
    flip = flip_from_direction(st_dir)
    n = len(bars)
    signal = np.zeros(n, dtype=np.int64)
    sl = np.full(n, np.nan, dtype=np.float64)
    tp = np.full(n, np.nan, dtype=np.float64)
    rows: list[SignalRow] = []

    for i in range(n):
        kind_flip = int(flip[i])
        if kind_flip == 0:
            continue
        status = status_for_flip(kind_flip, i, float(close[i]), float(ema_values[i]), config)
        assert status is not None
        atr_i = float(atr14[i]) if not is_na(atr14[i]) else float("nan")
        if status == "traded" and not is_na(atr_i) and atr_i > 0:
            level_sl, level_tp = sl_tp_for_signal(kind_flip, float(close[i]), atr_i, config)
            signal[i] = kind_flip
            sl[i] = level_sl
            tp[i] = level_tp
        elif status == "traded":
            # No 1R distance. The flip is not a trade and is not an EMA rejection.
            # Leave it out of the traded count by recording the bar as warmup only
            # when the indicators themselves are not ready (before the ATR seed).
            status = "warmup"
        rows.append(
            SignalRow(
                time=bars.time[i],
                bar_index=i,
                kind="flip_up" if kind_flip == 1 else "flip_down",
                close=float(close[i]),
                ema=float(ema_values[i]),
                atr14=atr_i,
                st_dir=int(st_dir[i]),
                status=status,
            )
        )

    return Frame(
        ema=ema_values,
        atr14=atr14,
        atr_st=atr_st,
        st_line=st_line,
        st_dir=st_dir,
        flip=flip,
        signal=signal,
        sl=sl,
        tp=tp,
        signals=rows,
    )
