"""Trade and signal metrics for All, IS and OOS.

OOS drawdown is rebuilt from OOS trades only, starting at start_equity,
so an in-sample equity peak does not carry into the OOS figure.
"""

from __future__ import annotations

from reference.engine import Trade
from reference.strategy import SignalRow


def _blank_metrics(start_equity: float) -> dict:
    return {
        "trades": 0,
        "longs": 0,
        "shorts": 0,
        "wins": 0,
        "losses": 0,
        "win_rate": None,
        "profit_factor": None,
        "avg_r": None,
        "net_r": 0.0,
        "max_drawdown_pct": 0.0,
        "final_equity": start_equity,
        "exits": {"sl": 0, "tp": 0, "flip": 0, "end_of_data": 0},
        "signals": {
            "traded": 0,
            "filtered_ema": 0,
            "side_disabled": 0,
            "warmup": 0,
        },
    }


def max_drawdown_pct(equity_points: list[float]) -> float:
    """Peak-to-trough drawdown in percent of the running peak."""
    if not equity_points:
        return 0.0
    peak = equity_points[0]
    worst = 0.0
    for equity in equity_points:
        if equity > peak:
            peak = equity
        if peak > 0:
            drawdown = (peak - equity) / peak * 100.0
            if drawdown > worst:
                worst = drawdown
    return worst


def equity_curve(trades: list[Trade], start_equity: float) -> list[float]:
    curve = [start_equity]
    for trade in trades:
        curve.append(trade.equity_after)
    return curve


def oos_equity_curve(trades: list[Trade], start_equity: float, risk_percent: float) -> list[float]:
    """Replay OOS R-multiples from start_equity, ignoring the IS equity path."""
    from reference.engine import update_equity

    curve = [start_equity]
    equity = start_equity
    for trade in trades:
        if trade.sample != "OOS":
            continue
        equity = update_equity(equity, trade.r_multiple, risk_percent)
        curve.append(equity)
    return curve


def _profit_factor(rs: list[float]):
    positive = sum(r for r in rs if r > 0)
    negative = sum(-r for r in rs if r < 0)
    if negative == 0:
        if positive == 0:
            return None
        return float("inf")
    return positive / negative


def _signal_counts(signals: list[SignalRow], sample: str | None, split_times: dict[int, str]) -> dict:
    counts = {"traded": 0, "filtered_ema": 0, "side_disabled": 0, "warmup": 0}
    for row in signals:
        row_sample = split_times.get(row.bar_index, "IS")
        if sample is not None and row_sample != sample:
            continue
        if row.status in counts:
            counts[row.status] += 1
    return counts


def signal_samples(signals: list[SignalRow], entry_close_by_index: dict[int, str]) -> dict[int, str]:
    return {row.bar_index: entry_close_by_index.get(row.bar_index, "IS") for row in signals}


def metrics_for_trades(
    trades: list[Trade],
    signals: list[SignalRow],
    start_equity: float,
    risk_percent: float,
    signal_sample_by_index: dict[int, str],
) -> dict:
    """Metrics for all, is and oos. OOS drawdown restarts at start_equity."""
    buckets = {"all": trades, "is": [t for t in trades if t.sample == "IS"], "oos": [t for t in trades if t.sample == "OOS"]}
    out = {}
    for name, subset in buckets.items():
        block = _blank_metrics(start_equity)
        block["trades"] = len(subset)
        block["longs"] = sum(1 for t in subset if t.side == "long")
        block["shorts"] = sum(1 for t in subset if t.side == "short")
        rs = [t.r_multiple for t in subset]
        block["wins"] = sum(1 for r in rs if r > 0)
        block["losses"] = sum(1 for r in rs if r < 0)
        block["win_rate"] = (block["wins"] / block["trades"]) if subset else None
        block["profit_factor"] = _profit_factor(rs) if subset else None
        block["avg_r"] = (sum(rs) / len(rs)) if subset else None
        block["net_r"] = float(sum(rs)) if subset else 0.0
        for trade in subset:
            if trade.exit_reason in block["exits"]:
                block["exits"][trade.exit_reason] += 1
        if name == "oos":
            curve = oos_equity_curve(trades, start_equity, risk_percent)
        elif name == "is":
            curve = equity_curve(subset, start_equity)
        else:
            curve = equity_curve(trades, start_equity)
        block["max_drawdown_pct"] = max_drawdown_pct(curve)
        block["final_equity"] = curve[-1] if curve else start_equity
        sample = None if name == "all" else name.upper()
        # signal_sample uses "IS"/"OOS"; all counts every status.
        if sample is None:
            counts = {"traded": 0, "filtered_ema": 0, "side_disabled": 0, "warmup": 0}
            for row in signals:
                if row.status in counts:
                    counts[row.status] += 1
            block["signals"] = counts
        else:
            block["signals"] = _signal_counts(signals, sample, signal_sample_by_index)
        out[name] = block
    return out
