"""The 17 checks from the showcase spec.

Tests 1, 2 and 4–10 build their own series. The parity test is a format and
logic test, not an MT5 result.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest
import yaml

from reference.config import Config, load_config
from reference.data import Bars, bar_duration, load_bars
from reference.engine import Trade, run_backtest
from reference.indicators import atr, ema, rma, true_range
from reference.metrics import max_drawdown_pct, metrics_for_trades, oos_equity_curve
from reference.strategy import Frame, flip_from_direction, sl_tp_for_signal, status_for_flip
from reference.supertrend import supertrend
from tools.check_mql5_static import check_root
from tools.check_pine_static import check_text

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable


def cfg(**overrides) -> Config:
    base = dict(
        ema_len=1,
        st_period=1,
        st_factor=3.0,
        atr_len=1,
        sl_atr=1.5,
        rr=2.0,
        risk_percent=1.0,
        warmup_bars=1,
        allow_long=True,
        allow_short=True,
        data_path="data/EURUSD_H1.csv",
        symbol="EURUSD",
        timeframe="H1",
        pip_size=0.0001,
        spread_pips=0.8,
        slippage_pips=0.1,
        start_equity=10000.0,
        split_date=datetime(2023, 1, 1, tzinfo=timezone.utc),
        output_dir="outputs",
        golden_bars=500,
    )
    base.update(overrides)
    return Config(**base)


def make_bars(rows: list[tuple[float, float, float, float]]) -> Bars:
    start = datetime(2020, 1, 6, tzinfo=timezone.utc)
    times = [start + timedelta(hours=i) for i in range(len(rows))]
    return Bars(
        time=times,
        open=np.array([r[0] for r in rows], dtype=np.float64),
        high=np.array([r[1] for r in rows], dtype=np.float64),
        low=np.array([r[2] for r in rows], dtype=np.float64),
        close=np.array([r[3] for r in rows], dtype=np.float64),
        tick_volume=np.ones(len(rows)),
        duplicates_dropped=0,
        weekday_gaps=0,
        path="synthetic",
    )


def blank_frame(n: int, atr_value: float = 0.01) -> Frame:
    return Frame(
        ema=np.zeros(n),
        atr14=np.full(n, atr_value),
        atr_st=np.full(n, atr_value),
        st_line=np.zeros(n),
        st_dir=np.ones(n, dtype=np.int64),
        flip=np.zeros(n, dtype=np.int64),
        signal=np.zeros(n, dtype=np.int64),
        sl=np.full(n, np.nan),
        tp=np.full(n, np.nan),
        signals=[],
    )


@pytest.fixture(scope="module")
def full_run():
    bars = load_bars(ROOT / "data" / "EURUSD_H1.csv")
    config = load_config(ROOT / "config.yaml")
    from reference.strategy import build_frame

    frame = build_frame(bars, config)
    trades = run_backtest(bars, frame, config)
    return bars, config, frame, trades


def test_01_indicators_by_hand():
    high = np.array([10.0, 11.0, 12.0, 11.0, 13.0])
    low = np.array([8.0, 9.0, 7.0, 10.0, 11.0])
    close = np.array([9.0, 10.0, 8.0, 10.5, 12.0])
    tr = true_range(high, low, close)
    expected_tr = np.array([2.0, 2.0, 5.0, 3.0, 2.5])
    assert np.allclose(tr, expected_tr, atol=1e-12)
    smoothed = rma(tr, 3)
    assert np.isnan(smoothed[0]) and np.isnan(smoothed[1])
    # SMA seed at index 2: mean(2, 2, 5) = 3. Then (3*2 + 3) / 3 = 3.
    assert abs(smoothed[2] - 3.0) < 1e-12
    assert abs(smoothed[3] - 3.0) < 1e-12
    assert abs(smoothed[4] - (3.0 * 2 + 2.5) / 3.0) < 1e-12
    series = ema(close, 3)
    # alpha = 0.5. Seed is the first close.
    hand = [9.0]
    for value in close[1:]:
        hand.append(0.5 * value + 0.5 * hand[-1])
    assert np.allclose(series, hand, atol=1e-12)


def test_02_wilder_differs_from_simple_average():
    # MT5 iATR is a simple moving average of true range, which is why the EA does not call iATR.
    tr_values = np.array([1.0] * 14 + [100.0, 100.0])
    high = tr_values.copy()
    low = np.zeros_like(tr_values)
    close = np.zeros_like(tr_values)
    wilder = atr(high, low, close, 14)
    simple = float(np.mean(true_range(high, low, close)[2:16]))
    assert abs(wilder[15] - simple) > 0.1


def test_03_seed_convergence(full_run, capsys):
    bars, config, _, _ = full_run
    offset = 1500
    ema_full = ema(bars.close, config.ema_len)
    atr_full = atr(bars.high, bars.low, bars.close, config.atr_len)
    _, dir_full = supertrend(bars.high, bars.low, bars.close, config.st_factor, config.st_period)
    ema_late = ema(bars.close[offset:], config.ema_len)
    atr_late = atr(bars.high[offset:], bars.low[offset:], bars.close[offset:], config.atr_len)
    _, dir_late = supertrend(
        bars.high[offset:], bars.low[offset:], bars.close[offset:], config.st_factor, config.st_period
    )
    start = offset + 1500
    end = start + 20000
    ema_diff = float(np.nanmax(np.abs(ema_full[start:end] - ema_late[start - offset : end - offset])))
    atr_diff = float(np.nanmax(np.abs(atr_full[start:end] - atr_late[start - offset : end - offset])))
    direction = dir_full[start : start + 20000]
    direction_late = dir_late[start - offset : start - offset + 20000]
    agreement = float(np.mean(direction == direction_late))
    print(
        f"seed convergence: EMA max abs diff {ema_diff:.3e}, "
        f"ATR max abs diff {atr_diff:.3e}, "
        f"Supertrend direction agreement {agreement:.6%} over {len(direction)} bars"
    )
    assert ema_diff < 1e-8
    assert atr_diff < 1e-8
    assert agreement >= 0.99
    assert len(bars) == 36860


def _documented_supertrend(high, low, close, factor, atr_period):
    """Transcription of the Pine v6 reference pseudo-code for ta.supertrend."""
    n = len(close)
    atr_values = atr(high, low, close, atr_period)
    line = [None] * n
    direction = [None] * n
    final_lower = [None] * n
    final_upper = [None] * n

    def na(value):
        return value is None

    def nz(value):
        return 0.0 if value is None else value

    def gt(a, b):
        if a is None or b is None:
            return False
        return a > b

    def lt(a, b):
        if a is None or b is None:
            return False
        return a < b

    for i in range(n):
        src = (float(high[i]) + float(low[i])) / 2.0
        atr_i = None if np.isnan(atr_values[i]) else float(atr_values[i])
        upper_band = None if atr_i is None else src + factor * atr_i
        lower_band = None if atr_i is None else src - factor * atr_i
        prev_lower = 0.0 if i == 0 else nz(final_lower[i - 1])
        prev_upper = 0.0 if i == 0 else nz(final_upper[i - 1])
        close_prev = None if i == 0 else float(close[i - 1])
        lower_band = lower_band if (gt(lower_band, prev_lower) or lt(close_prev, prev_lower)) else prev_lower
        upper_band = upper_band if (lt(upper_band, prev_upper) or gt(close_prev, prev_upper)) else prev_upper
        prev_st = None if i == 0 else line[i - 1]
        atr_prev = None if i == 0 or np.isnan(atr_values[i - 1]) else float(atr_values[i - 1])
        if na(atr_prev):
            _direction = 1
        elif (not na(prev_st)) and prev_st == prev_upper:
            _direction = -1 if gt(float(close[i]), upper_band) else 1
        else:
            _direction = 1 if lt(float(close[i]), lower_band) else -1
        super_trend = lower_band if _direction == -1 else upper_band
        final_lower[i] = lower_band
        final_upper[i] = upper_band
        line[i] = super_trend
        direction[i] = _direction
    return line, direction


def _first_principles_supertrend(high, low, close, factor, atr_period):
    """Same rules written as running state instead of a bar-array transcription."""
    atr_values = atr(high, low, close, atr_period)
    prev_lower = None
    prev_upper = None
    prev_line = None
    prev_atr = None
    prev_close = None
    lines = []
    dirs = []
    for i in range(len(close)):
        src = (float(high[i]) + float(low[i])) / 2.0
        atr_i = None if np.isnan(atr_values[i]) else float(atr_values[i])
        raw_upper = None if atr_i is None else src + factor * atr_i
        raw_lower = None if atr_i is None else src - factor * atr_i
        base_lower = 0.0 if prev_lower is None else prev_lower
        base_upper = 0.0 if prev_upper is None else prev_upper
        use_lower = (raw_lower is not None and raw_lower > base_lower) or (
            prev_close is not None and prev_close < base_lower
        )
        use_upper = (raw_upper is not None and raw_upper < base_upper) or (
            prev_close is not None and prev_close > base_upper
        )
        lower = raw_lower if use_lower else base_lower
        upper = raw_upper if use_upper else base_upper
        if prev_atr is None:
            direction = 1
        elif prev_line is not None and prev_line == base_upper:
            direction = -1 if (upper is not None and float(close[i]) > upper) else 1
        else:
            direction = 1 if (lower is not None and float(close[i]) < lower) else -1
        line = lower if direction == -1 else upper
        lines.append(line)
        dirs.append(direction)
        prev_lower = lower
        prev_upper = upper
        prev_line = line
        prev_atr = atr_i
        prev_close = float(close[i])
    return lines, dirs


def test_04_supertrend_flip_and_reference_code():
    close = [100.0]
    for _ in range(39):
        close.append(close[-1] + 0.01)
    for _ in range(80):
        close.append(close[-1] + 1.0)
    peak = len(close) - 1
    for _ in range(80):
        close.append(close[-1] - 2.0)
    close = np.array(close, dtype=np.float64)
    high = close + 0.15
    low = close - 0.15
    line, direction = supertrend(high, low, close, 3.0, 10)
    flips_down = [
        i for i in range(1, len(direction)) if direction[i] == 1 and direction[i - 1] == -1
    ]
    assert flips_down == [i for i in flips_down if i > peak]
    assert len(flips_down) == 1
    assert direction[peak] == -1  # up-trend
    assert direction[flips_down[0]] == 1  # down-trend after the flip
    documented_line, documented_dir = _documented_supertrend(high, low, close, 3.0, 10)
    principle_line, principle_dir = _first_principles_supertrend(high, low, close, 3.0, 10)
    for index in (0, 10, 50, 90, 121):
        assert documented_dir[index] == principle_dir[index] == int(direction[index])
        for value in (documented_line[index], principle_line[index], float(line[index])):
            if documented_line[index] is None:
                assert principle_line[index] is None and np.isnan(line[index])
            else:
                assert abs(value - documented_line[index]) < 1e-12


def test_05_signals_and_filter():
    allowed = cfg(warmup_bars=5, allow_long=True, allow_short=True)
    assert status_for_flip(1, 10, 1.0, 1.1, allowed) == "filtered_ema"
    assert status_for_flip(-1, 10, 1.2, 1.1, allowed) == "filtered_ema"
    blocked = cfg(warmup_bars=5, allow_long=False, allow_short=True)
    assert status_for_flip(1, 10, 1.2, 1.1, blocked) == "side_disabled"
    assert status_for_flip(1, 3, 1.2, 1.0, allowed) == "warmup"
    assert status_for_flip(1, 10, 1.2, 1.1, allowed) == "traded"


def test_06_entry_and_costs():
    config = cfg(sl_atr=1.5, rr=2.0, warmup_bars=1)
    rows = [
        (1.10, 1.11, 1.09, 1.10),
        (1.10, 1.12, 1.00, 1.10),  # low pierces the stop; entry bar must not exit
        (1.09, 1.095, 1.08, 1.085),
    ]
    bars = make_bars(rows)
    frame = blank_frame(3, atr_value=0.01)
    frame.signal[1] = 1
    frame.flip[1] = 1
    frame.atr14[1] = 0.01
    frame.sl[1] = 1.085
    frame.tp[1] = 1.130
    trades = run_backtest(bars, frame, config)
    assert len(trades) == 1
    trade = trades[0]
    cost = config.cost
    assert abs(trade.entry_price - (1.10 + cost)) < 1e-12
    assert trade.exit_reason == "sl"
    assert trade.exit_index == 2
    risk_dist = 1.5 * 0.01
    expected = -1.0 - (2.0 * cost) / risk_dist
    assert abs(trade.r_multiple - expected) < 1e-9


def test_07_sl_tp_levels_stay_fixed():
    config = cfg(sl_atr=1.5, rr=2.0, warmup_bars=1)
    close = 1.25
    atr_value = 0.002
    sl, tp = sl_tp_for_signal(1, close, atr_value, config)
    assert abs(sl - (close - 1.5 * atr_value)) < 1e-12
    assert abs(tp - (close + 2.0 * 1.5 * atr_value)) < 1e-12
    sl_s, tp_s = sl_tp_for_signal(-1, close, atr_value, config)
    assert abs(sl_s - (close + 1.5 * atr_value)) < 1e-12
    assert abs(tp_s - (close - 2.0 * 1.5 * atr_value)) < 1e-12
    rows = [
        (close, close, close, close),
        (close, close + 0.0001, close - 0.0001, close),
        (close, close + 0.0001, sl + 0.0001, close),
    ]
    bars = make_bars(rows)
    frame = blank_frame(3, atr_value)
    frame.signal[1] = 1
    frame.flip[1] = 1
    frame.atr14[1] = atr_value
    frame.sl[1] = sl
    frame.tp[1] = tp
    trades = run_backtest(bars, frame, config)
    assert len(trades) == 1
    assert abs(trades[0].sl - sl) < 1e-12
    assert abs(trades[0].tp - tp) < 1e-12


def _one_exit(config, side, sl, tp, bar):
    rows = [
        (1.5, 1.5, 1.5, 1.5),
        (1.5, 1.5, 1.5, 1.5),
        bar,
    ]
    bars = make_bars(rows)
    frame = blank_frame(3, 0.01)
    frame.signal[1] = 1 if side == "long" else -1
    frame.flip[1] = frame.signal[1]
    frame.atr14[1] = 0.01
    frame.sl[1] = sl
    frame.tp[1] = tp
    trades = run_backtest(bars, frame, config)
    assert len(trades) == 1
    return trades[0]


def test_08_gap_exits():
    config = cfg(warmup_bars=1)
    long_sl = _one_exit(config, "long", 1.0, 2.0, (0.9, 0.95, 0.8, 0.85))
    assert long_sl.exit_reason == "sl" and abs(long_sl.exit_level - 0.9) < 1e-12
    long_tp = _one_exit(config, "long", 1.0, 2.0, (2.1, 2.2, 2.05, 2.1))
    assert long_tp.exit_reason == "tp" and abs(long_tp.exit_level - 2.1) < 1e-12
    short_sl = _one_exit(config, "short", 2.0, 1.0, (2.2, 2.3, 2.1, 2.15))
    assert short_sl.exit_reason == "sl" and abs(short_sl.exit_level - 2.2) < 1e-12
    short_tp = _one_exit(config, "short", 2.0, 1.0, (0.9, 0.95, 0.8, 0.85))
    assert short_tp.exit_reason == "tp" and abs(short_tp.exit_level - 0.9) < 1e-12


def test_09_intrabar_path_rule():
    config = cfg(warmup_bars=1)
    # Open closer to the high: high-first path.
    long_high = _one_exit(config, "long", 1.0, 2.0, (1.7, 2.1, 0.5, 1.2))
    short_high = _one_exit(config, "short", 2.0, 1.0, (1.7, 2.1, 0.9, 1.2))
    assert long_high.exit_reason == "tp"
    assert short_high.exit_reason == "sl"
    # Open closer to the low: low-first path.
    long_low = _one_exit(config, "long", 1.0, 2.0, (1.2, 2.1, 0.9, 1.5))
    short_low = _one_exit(config, "short", 2.0, 1.0, (1.2, 2.1, 0.9, 1.5))
    assert long_low.exit_reason == "sl"
    assert short_low.exit_reason == "tp"
    # A tie uses the low-first path.
    long_tie = _one_exit(config, "long", 1.0, 2.0, (1.5, 2.0, 1.0, 1.5))
    short_tie = _one_exit(config, "short", 2.0, 1.0, (1.5, 2.0, 1.0, 1.5))
    assert long_tie.exit_reason == "sl"
    assert short_tie.exit_reason == "tp"


def test_10_flip_exit_and_reversal():
    config = cfg(warmup_bars=1)
    rows = [
        (1.20, 1.21, 1.19, 1.20),
        (1.20, 1.22, 1.19, 1.20),
        (1.19, 1.21, 1.17, 1.18),
        (1.18, 1.19, 1.17, 1.18),
    ]
    bars = make_bars(rows)
    frame = blank_frame(4, 0.01)
    frame.signal[1] = 1
    frame.flip[1] = 1
    frame.atr14[1] = 0.01
    frame.sl[1] = 0.50
    frame.tp[1] = 3.00
    frame.signal[2] = -1
    frame.flip[2] = -1
    frame.atr14[2] = 0.01
    frame.sl[2] = 2.00
    frame.tp[2] = 0.50
    trades = run_backtest(bars, frame, config)
    assert len(trades) == 2
    assert trades[0].side == "long"
    assert trades[0].exit_reason == "flip"
    assert abs(trades[0].exit_level - 1.18) < 1e-12
    assert trades[1].side == "short"
    assert trades[1].signal_index == trades[0].exit_index
    assert abs(trades[1].entry_level - 1.18) < 1e-12
    assert trades[1].exit_reason == "end_of_data"
    # Opposite flip that fails the fresh-signal filter only closes.
    frame.signal[2] = 0
    closed_only = run_backtest(bars, frame, config)
    assert len(closed_only) == 1
    assert closed_only[0].exit_reason == "flip"


def test_11_no_lookahead(full_run):
    bars, config, frame, trades = full_run
    from reference.strategy import build_frame

    cut = 25000
    short_bars = bars.slice_to(cut)
    short_frame = build_frame(short_bars, config)
    short_trades = run_backtest(short_bars, short_frame, config)
    assert np.array_equal(frame.signal[:cut], short_frame.signal)
    assert np.array_equal(frame.flip[:cut], short_frame.flip)
    by_key = {(trade.signal_index, trade.side): trade for trade in short_trades}
    compared = 0
    for trade in trades:
        if trade.exit_index < cut and trade.exit_reason != "end_of_data":
            other = by_key[(trade.signal_index, trade.side)]
            assert other.exit_reason == trade.exit_reason
            assert other.exit_index == trade.exit_index
            assert abs(other.entry_price - trade.entry_price) < 1e-12
            assert abs(other.exit_price - trade.exit_price) < 1e-12
            assert abs(other.sl - trade.sl) < 1e-12
            assert abs(other.r_multiple - trade.r_multiple) < 1e-9
            compared += 1
    assert compared > 0


def test_12_warmup(full_run):
    bars, config, _, trades = full_run
    assert config.warmup_bars == 1000
    assert trades
    assert all(trade.signal_index >= config.warmup_bars for trade in trades)
    assert bars.time[trades[0].signal_index] >= bars.time[config.warmup_bars]


def test_13_is_oos_split_and_rebuilt_drawdown(full_run):
    bars, config, _, trades = full_run
    duration = bar_duration(bars.time)
    assert config.split_date == datetime(2023, 1, 1, tzinfo=timezone.utc)
    saw_is = saw_oos = False
    for trade in trades:
        entry_close = bars.time[trade.signal_index] + duration
        if entry_close < config.split_date:
            assert trade.sample == "IS"
            saw_is = True
        else:
            assert trade.sample == "OOS"
            saw_oos = True
    assert saw_is and saw_oos
    curve = oos_equity_curve(trades, config.start_equity, config.risk_percent)
    assert curve[0] == 10000

    def fake(sample, r_value, equity_after):
        return Trade(
            trade_id=1,
            side="long",
            signal_time=datetime(2022, 1, 1, tzinfo=timezone.utc),
            signal_index=0,
            entry_price=1.0,
            entry_level=1.0,
            sl=0.9,
            tp=1.2,
            atr14=0.01,
            exit_time=datetime(2022, 1, 2, tzinfo=timezone.utc),
            exit_index=1,
            exit_price=1.0,
            exit_level=1.0,
            exit_reason="tp",
            bars_held=1,
            r_multiple=r_value,
            equity_after=equity_after,
            sample=sample,
        )

    synthetic = [
        fake("IS", 100.0, 20000.0),
        fake("IS", -25.0, 15000.0),
        fake("OOS", 10.0, 16500.0),
        fake("OOS", -20.0, 13200.0),
    ]
    metrics = metrics_for_trades(synthetic, [], 10000.0, 1.0, {})
    assert abs(metrics["oos"]["max_drawdown_pct"] - 20.0) < 1e-9
    assert abs(metrics["all"]["max_drawdown_pct"] - 34.0) < 1e-9
    assert metrics["oos"]["final_equity"] == pytest.approx(8800.0)
    rebuilt = oos_equity_curve(synthetic, 10000.0, 1.0)
    assert rebuilt[0] == 10000
    assert max_drawdown_pct(rebuilt) == pytest.approx(20.0)


def test_14_determinism(tmp_path):
    raw = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    from run_reference import main

    for name in ("a", "b"):
        raw["output_dir"] = str(tmp_path / name)
        path = tmp_path / f"{name}.yaml"
        path.write_text(yaml.safe_dump(raw), encoding="utf-8")
        assert main(["--config", str(path)]) == 0
    for filename in ("trades.csv", "signals.csv", "golden_bars.csv"):
        assert (tmp_path / "a" / filename).read_bytes() == (tmp_path / "b" / filename).read_bytes()
    golden = (tmp_path / "a" / "golden_bars.csv").read_text(encoding="utf-8").splitlines()
    assert golden[0].split(",") == [
        "time",
        "close",
        "ema",
        "atr14",
        "atr_st",
        "st_line",
        "st_dir",
        "flip",
        "signal",
        "sl",
        "tp",
    ]
    assert len(golden) == 501
    for line in golden[1:]:
        parts = line.split(",")
        assert parts[6] in {"-1", "1"}
        assert parts[7] in {"-1", "0", "1"}
        assert parts[8] in {"-1", "0", "1"}
        if parts[8] == "0":
            assert parts[9] == "" and parts[10] == ""
        else:
            assert parts[9] != "" and parts[10] != ""


def test_15_input_parity():
    raw = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    pine = (ROOT / "pine" / "SupertrendEMAStrategy.pine").read_text(encoding="utf-8")
    mql = (ROOT / "mql5" / "Experts" / "PineSupertrendEA.mq5").read_text(encoding="utf-8")
    import re

    pine_found = {
        name: _num(value)
        for name, value in re.findall(
            r"^\s*(i_\w+)\s*=\s*input\.(?:int|float|bool)\(\s*([^,\n\)]+)",
            pine,
            flags=re.M,
        )
    }
    mql_found = {
        name: _num(value)
        for name, value in re.findall(
            r"^\s*input\s+\w+\s+(Inp\w+)\s*=\s*([^;]+);",
            mql,
            flags=re.M,
        )
    }
    rows = [
        ("ema_len", "i_ema_len", "InpEmaLen", 200),
        ("st_period", "i_st_period", "InpStPeriod", 10),
        ("st_factor", "i_st_factor", "InpStFactor", 3.0),
        ("atr_len", "i_atr_len", "InpAtrLen", 14),
        ("sl_atr", "i_sl_atr", "InpSlAtr", 1.5),
        ("rr", "i_rr", "InpRR", 2.0),
        ("risk_percent", "i_risk_percent", "InpRiskPercent", 1.0),
        ("warmup_bars", "i_warmup_bars", "InpWarmupBars", 1000),
        ("allow_long", "i_allow_long", "InpAllowLong", True),
        ("allow_short", "i_allow_short", "InpAllowShort", True),
    ]
    for key, pine_name, mql_name, expected in rows:
        assert _same(raw[key], pine_found[pine_name])
        assert _same(raw[key], mql_found[mql_name])
        assert _same(raw[key], expected)


def _num(token: str):
    token = token.strip()
    if len(token) >= 2 and token[0] == '"' and token[-1] == '"':
        return token[1:-1]
    if token in ("true", "false"):
        return token == "true"
    if "." in token:
        return float(token)
    return int(token)


def _same(left, right) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return bool(left) is bool(right)
    return abs(float(left) - float(right)) < 1e-9


def test_16_port_blocks_and_static_checks(tmp_path):
    pine_path = ROOT / "pine" / "SupertrendEMAStrategy.pine"
    pine_text = pine_path.read_text(encoding="utf-8")
    assert check_text(pine_text) == []
    assert check_root(ROOT) == []
    proc_pine = subprocess.run(
        [PY, str(ROOT / "tools" / "check_pine_static.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    proc_mql = subprocess.run(
        [PY, str(ROOT / "tools" / "check_mql5_static.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_pine.returncode == 0 and "PASS" in proc_pine.stdout
    assert proc_mql.returncode == 0 and "PASS" in proc_mql.stdout
    broken_pine = "\n".join(pine_text.splitlines()[1:])
    pine_errors = check_text(broken_pine)
    assert pine_errors and any("version" in err for err in pine_errors)
    broken_root = tmp_path / "broken"
    shutil.copytree(ROOT / "mql5", broken_root / "mql5")
    expert = broken_root / "mql5" / "Experts" / "PineSupertrendEA.mq5"
    expert.write_text(
        expert.read_text(encoding="utf-8") + "\ndouble leak = iATR(_Symbol, PERIOD_CURRENT, 14);\n",
        encoding="utf-8",
    )
    mql_errors = check_root(broken_root)
    assert mql_errors and any("iATR" in err for err in mql_errors)
    names = []
    for path in [pine_path, * (ROOT / "mql5").rglob("*.mq*")]:
        text = path.read_text(encoding="utf-8")
        names.extend(__import__("re").findall(r"PORT:begin\s+(\w+)", text))
    for required in (
        "true_range",
        "rma",
        "ema",
        "supertrend",
        "flip",
        "signal",
        "sl_tp",
        "sizing",
        "flip_exit",
        "entry",
    ):
        assert names.count(required) >= 2


def test_17_parity_compare_tool(tmp_path):
    """Format and logic test of the journal parser. Not an MT5 result."""
    header = "time,close,ema,atr14,atr_st,st_line,st_dir,flip,signal,sl,tp"
    rows = []
    for i in range(40):
        stamp = datetime(2024, 11, 1, tzinfo=timezone.utc) + timedelta(hours=i)
        signal = 1 if i == 10 else 0
        sl = "1.100000" if signal else ""
        tp = "1.120000" if signal else ""
        rows.append(
            f"{stamp.strftime('%Y-%m-%d %H:%M')},1.10{i:04d},1.090000,0.001000,0.001100,"
            f"1.080000,1,0,{signal},{sl},{tp}"
        )
    # The close field above is not a fixed 6-decimal price. Rebuild cleanly.
    rows = []
    for i in range(40):
        stamp = datetime(2024, 11, 1) + timedelta(hours=i)
        signal = 1 if i == 10 else 0
        sl = "1.100000" if signal else ""
        tp = "1.120000" if signal else ""
        close = 1.08 + i * 0.0001
        rows.append(
            f"{stamp.strftime('%Y-%m-%d %H:%M')},{close:.6f},1.090000,0.001000,0.001100,"
            f"1.080000,-1,0,{signal},{sl},{tp}"
        )
    golden = tmp_path / "golden.csv"
    golden.write_text(header + "\n" + "\n".join(rows) + "\n", encoding="utf-8")

    def wrap(lines, encoding):
        path = tmp_path / f"journal_{encoding}.log"
        body = "\n".join(
            f"2024.11.29 22:00:00.123\tPineSupertrendEA (EURUSD,H1)\tPARITY,{line}" for line in lines
        )
        path.write_text(body + "\n", encoding=encoding)
        return path

    def run(journal, extra=None):
        cmd = [
            PY,
            str(ROOT / "tools" / "compare_parity.py"),
            "--journal",
            str(journal),
            "--golden",
            str(golden),
        ]
        if extra:
            cmd.extend(extra)
        return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)

    good_lines = [line for line in rows]
    for encoding in ("utf-8", "utf-16"):
        result = run(wrap(good_lines, encoding))
        assert result.returncode == 0, result.stdout + result.stderr
        assert "PASS" in result.stdout

    flipped = good_lines.copy()
    flipped[3] = flipped[3].replace(",-1,0,", ",1,0,", 1)
    bad_dir = run(wrap(flipped, "utf-8"))
    assert bad_dir.returncode != 0 and "st_dir" in bad_dir.stdout

    shifted_ema = []
    for i, line in enumerate(good_lines):
        parts = line.split(",")
        if i == 5:
            parts[2] = f"{float(parts[2]) + 1e-3:.6f}"
        shifted_ema.append(",".join(parts))
    bad_ema = run(wrap(shifted_ema, "utf-8"))
    assert bad_ema.returncode != 0 and "ema" in bad_ema.stdout

    kept = good_lines[:36]
    missing = run(wrap(kept, "utf-8"))
    assert missing.returncode != 0
    assert "missing" in missing.stdout.lower() or "95%" in missing.stdout

    early = []
    for line in good_lines:
        stamp = datetime.strptime(line.split(",")[0], "%Y-%m-%d %H:%M") - timedelta(hours=2)
        early.append(stamp.strftime("%Y-%m-%d %H:%M") + line[len(line.split(",")[0]) :])
    shifted = run(wrap(early, "utf-8"), ["--time-shift-hours", "2"])
    assert shifted.returncode == 0, shifted.stdout + shifted.stderr
