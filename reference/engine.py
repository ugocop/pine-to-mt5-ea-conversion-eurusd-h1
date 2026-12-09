"""Bar loop: intrabar exits, flip exit, entry at the signal close, costs, R, equity.

Order on bar i:
1. Intrabar stop/target for a position opened on an earlier bar.
2. At the close, if i >= warmup: opposite flip closes at the close, then a
   fresh signal opens at the close.
3. On the last bar, an open position is closed at the close (end_of_data).

A position is never stopped out on its own entry bar. The both-hit path
follows the TradingView broker emulator: open closer to the high goes
open → high → low → close; otherwise, including a tie, open → low → high → close.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np

from reference.config import Config
from reference.data import Bars, bar_duration
from reference.indicators import is_na
from reference.strategy import Frame


@dataclass
class Trade:
    trade_id: int
    side: str
    signal_time: datetime
    signal_index: int
    entry_price: float
    entry_level: float
    sl: float
    tp: float
    atr14: float
    exit_time: datetime
    exit_index: int
    exit_price: float
    exit_level: float
    exit_reason: str
    bars_held: int
    r_multiple: float
    equity_after: float
    sample: str


@dataclass
class Position:
    side: str
    signal_index: int
    entry_price: float
    entry_level: float
    sl: float
    tp: float
    atr14: float
    risk_dist: float


def _sample_for(entry_close: datetime, split: datetime) -> str:
    return "IS" if entry_close < split else "OOS"


def _r_multiple(side: str, entry_price: float, exit_price: float, risk_dist: float) -> float:
    if side == "long":
        signed = exit_price - entry_price
    else:
        signed = entry_price - exit_price
    return signed / risk_dist


def update_equity(equity: float, r_multiple: float, risk_percent: float) -> float:
    return equity * (1.0 + r_multiple * risk_percent / 100.0)


def intrabar_exit(side: str, sl: float, tp: float, open_: float, high: float, low: float):
    """Return (reason, raw_exit_level) or None. Long rules; short is the mirror."""
    if side == "long":
        if open_ <= sl:
            return "sl", open_
        if open_ >= tp:
            return "tp", open_
        hit_sl = low <= sl
        hit_tp = high >= tp
        if hit_sl and not hit_tp:
            return "sl", sl
        if hit_tp and not hit_sl:
            return "tp", tp
        if hit_sl and hit_tp:
            # Open closer to the high → high first → target. Tie → low first → stop.
            if (high - open_) < (open_ - low):
                return "tp", tp
            return "sl", sl
        return None

    # Short: stop is above, target is below.
    if open_ >= sl:
        return "sl", open_
    if open_ <= tp:
        return "tp", open_
    hit_sl = high >= sl
    hit_tp = low <= tp
    if hit_sl and not hit_tp:
        return "sl", sl
    if hit_tp and not hit_sl:
        return "tp", tp
    if hit_sl and hit_tp:
        if (high - open_) < (open_ - low):
            return "sl", sl
        return "tp", tp
    return None


def run_backtest(bars: Bars, frame: Frame, config: Config) -> list[Trade]:
    n = len(bars)
    if n == 0:
        return []
    duration = bar_duration(bars.time)
    cost = config.cost
    equity = config.start_equity
    position: Position | None = None
    trades: list[Trade] = []

    def close_position(pos: Position, exit_index: int, reason: str, exit_level: float) -> None:
        nonlocal equity, position
        if pos.side == "long":
            exit_price = exit_level - cost
        else:
            exit_price = exit_level + cost
        r_value = _r_multiple(pos.side, pos.entry_price, exit_price, pos.risk_dist)
        equity = update_equity(equity, r_value, config.risk_percent)
        entry_close = bars.time[pos.signal_index] + duration
        trades.append(
            Trade(
                trade_id=len(trades) + 1,
                side=pos.side,
                signal_time=bars.time[pos.signal_index],
                signal_index=pos.signal_index,
                entry_price=pos.entry_price,
                entry_level=pos.entry_level,
                sl=pos.sl,
                tp=pos.tp,
                atr14=pos.atr14,
                exit_time=bars.time[exit_index],
                exit_index=exit_index,
                exit_price=exit_price,
                exit_level=exit_level,
                exit_reason=reason,
                bars_held=exit_index - pos.signal_index,
                r_multiple=r_value,
                equity_after=equity,
                sample=_sample_for(entry_close, config.split_date),
            )
        )
        position = None

    def open_position(i: int, side_sign: int) -> None:
        nonlocal position
        raw_close = float(bars.close[i])
        atr14 = float(frame.atr14[i])
        risk_dist = config.sl_atr * atr14
        if is_na(atr14) or risk_dist <= 0:
            return
        if side_sign == 1:
            entry_price = raw_close + cost
            side = "long"
        else:
            entry_price = raw_close - cost
            side = "short"
        position = Position(
            side=side,
            signal_index=i,
            entry_price=entry_price,
            entry_level=raw_close,
            sl=float(frame.sl[i]),
            tp=float(frame.tp[i]),
            atr14=atr14,
            risk_dist=risk_dist,
        )

    for i in range(n):
        if position is not None and position.signal_index < i:
            hit = intrabar_exit(
                position.side,
                position.sl,
                position.tp,
                float(bars.open[i]),
                float(bars.high[i]),
                float(bars.low[i]),
            )
            if hit is not None:
                close_position(position, i, hit[0], hit[1])

        if i >= config.warmup_bars and position is not None:
            flip = int(frame.flip[i])
            opposite = (position.side == "long" and flip == -1) or (
                position.side == "short" and flip == 1
            )
            if opposite:
                close_position(position, i, "flip", float(bars.close[i]))

        if i >= config.warmup_bars and position is None:
            side_sign = int(frame.signal[i])
            if side_sign != 0:
                open_position(i, side_sign)

        if i == n - 1 and position is not None:
            close_position(position, i, "end_of_data", float(bars.close[i]))

    return trades


def entry_close_time(signal_time: datetime, duration: timedelta) -> datetime:
    return signal_time + duration
