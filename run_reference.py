"""CLI: python run_reference.py --config config.yaml [--split YYYY-MM-DD]."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from reference.config import ConfigError, load_config
from reference.data import DataError, bar_duration, load_bars
from reference.engine import Trade, run_backtest
from reference.metrics import metrics_for_trades
from reference.parity import write_golden_bars
from reference.report import write_drawdown_chart, write_equity_chart, write_price_chart, write_report
from reference.strategy import build_frame


def _json_value(value):
    if value is None:
        return None
    if value == float("inf"):
        return "inf"
    if isinstance(value, float):
        return value
    return value


def _metrics_json(metrics: dict) -> dict:
    out = {}
    for name, block in metrics.items():
        copied = {
            "trades": block["trades"],
            "longs": block["longs"],
            "shorts": block["shorts"],
            "wins": block["wins"],
            "losses": block["losses"],
            "win_rate": _json_value(block["win_rate"]),
            "profit_factor": _json_value(block["profit_factor"]),
            "avg_r": _json_value(block["avg_r"]),
            "net_r": block["net_r"],
            "max_drawdown_pct": block["max_drawdown_pct"],
            "final_equity": block["final_equity"],
            "exits": dict(block["exits"]),
            "signals": dict(block["signals"]),
        }
        out[name] = copied
    return out


def _write_trades(path: Path, trades: list[Trade]) -> None:
    header = (
        "trade_id,side,signal_time,entry_price,entry_level,sl,tp,atr14,"
        "exit_time,exit_price,exit_level,exit_reason,bars_held,r_multiple,"
        "equity_after,sample"
    )
    lines = [header]
    for trade in trades:
        lines.append(
            ",".join(
                [
                    str(trade.trade_id),
                    trade.side,
                    trade.signal_time.strftime("%Y-%m-%d %H:%M:%S"),
                    f"{trade.entry_price:.10f}",
                    f"{trade.entry_level:.10f}",
                    f"{trade.sl:.10f}",
                    f"{trade.tp:.10f}",
                    f"{trade.atr14:.10f}",
                    trade.exit_time.strftime("%Y-%m-%d %H:%M:%S"),
                    f"{trade.exit_price:.10f}",
                    f"{trade.exit_level:.10f}",
                    trade.exit_reason,
                    str(trade.bars_held),
                    f"{trade.r_multiple:.10f}",
                    f"{trade.equity_after:.10f}",
                    trade.sample,
                ]
            )
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_signals(path: Path, frame) -> None:
    header = "time,kind,close,ema,atr14,st_dir,status"
    lines = [header]
    for row in frame.signals:
        atr_text = "" if row.atr14 != row.atr14 else f"{row.atr14:.10f}"
        lines.append(
            ",".join(
                [
                    row.time.strftime("%Y-%m-%d %H:%M:%S"),
                    row.kind,
                    f"{row.close:.10f}",
                    f"{row.ema:.10f}",
                    atr_text,
                    str(row.st_dir),
                    row.status,
                ]
            )
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python reference backtest")
    parser.add_argument("--config", required=True)
    parser.add_argument("--split", default=None, help="Override split date YYYY-MM-DD")
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parent
    try:
        config = load_config(args.config, split_override=args.split)
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2

    data_path = Path(config.data_path)
    if not data_path.is_absolute():
        data_path = root / data_path
    try:
        bars = load_bars(data_path)
    except DataError as exc:
        print(f"data error: {exc}", file=sys.stderr)
        return 2

    frame = build_frame(bars, config)
    trades = run_backtest(bars, frame, config)
    duration = bar_duration(bars.time)
    signal_sample = {}
    for row in frame.signals:
        entry_close = bars.time[row.bar_index] + duration
        signal_sample[row.bar_index] = "IS" if entry_close < config.split_date else "OOS"
    metrics = metrics_for_trades(
        trades, frame.signals, config.start_equity, config.risk_percent, signal_sample
    )

    out_dir = Path(config.output_dir)
    if not out_dir.is_absolute():
        out_dir = root / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    _write_trades(out_dir / "trades.csv", trades)
    _write_signals(out_dir / "signals.csv", frame)
    golden_n = write_golden_bars(out_dir / "golden_bars.csv", bars, frame, config)
    write_equity_chart(out_dir / "equity.png", bars, trades, config)
    write_drawdown_chart(out_dir / "drawdown.png", bars, trades, config)
    write_price_chart(out_dir / "price_trades.png", bars, frame, trades)

    summary = {
        "symbol": config.symbol,
        "timeframe": config.timeframe,
        "bars": len(bars),
        "first_bar": bars.time[0].strftime("%Y-%m-%d %H:%M:%S"),
        "last_bar": bars.time[-1].strftime("%Y-%m-%d %H:%M:%S"),
        "duplicates_dropped": bars.duplicates_dropped,
        "weekday_gaps_over_3h": bars.weekday_gaps,
        "split_date": config.split_date.strftime("%Y-%m-%d %H:%M:%S"),
        "golden_rows": golden_n,
        "config": {
            "ema_len": config.ema_len,
            "st_period": config.st_period,
            "st_factor": config.st_factor,
            "atr_len": config.atr_len,
            "sl_atr": config.sl_atr,
            "rr": config.rr,
            "risk_percent": config.risk_percent,
            "warmup_bars": config.warmup_bars,
            "allow_long": config.allow_long,
            "allow_short": config.allow_short,
            "pip_size": config.pip_size,
            "spread_pips": config.spread_pips,
            "slippage_pips": config.slippage_pips,
            "start_equity": config.start_equity,
            "cost_per_side": config.cost,
        },
        "metrics": _metrics_json(metrics),
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    source_path = data_path.parent / "SOURCE.md"
    source_text = source_path.read_text(encoding="utf-8") if source_path.is_file() else ""
    write_report(
        out_dir / "report.html",
        bars,
        trades,
        metrics,
        config,
        source_text,
        root,
        {
            "equity": out_dir / "equity.png",
            "drawdown": out_dir / "drawdown.png",
            "price": out_dir / "price_trades.png",
        },
    )

    all_m = metrics["all"]
    is_m = metrics["is"]
    oos_m = metrics["oos"]
    print(
        f"Loaded {data_path}: {len(bars)} bars, "
        f"{bars.time[0].strftime('%Y-%m-%d %H:%M:%S')} to "
        f"{bars.time[-1].strftime('%Y-%m-%d %H:%M:%S')} UTC"
    )
    print(
        f"Trades: {all_m['trades']} (IS {is_m['trades']}, OOS {oos_m['trades']})"
    )
    print(
        f"Net R: all {all_m['net_r']:.4f}, IS {is_m['net_r']:.4f}, OOS {oos_m['net_r']:.4f}"
    )
    print(
        "Wrote trades.csv, signals.csv, summary.json, golden_bars.csv, "
        "equity.png, drawdown.png, price_trades.png, report.html"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
