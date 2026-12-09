"""Charts and a self-contained HTML report. Matplotlib only, no mplfinance."""

from __future__ import annotations

import base64
import html
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.lines import Line2D

from reference.config import Config
from reference.data import Bars
from reference.engine import Trade
from reference.strategy import Frame


def _fmt_num(value, digits: int, blank: str = "—") -> str:
    if value is None:
        return blank
    if value == float("inf"):
        return "∞"
    return f"{value:.{digits}f}"


def _fmt_rate(value) -> str:
    if value is None:
        return "—"
    return f"{value * 100:.1f}%"


def commentary(metrics: dict) -> list[str]:
    """3–6 lines from the actual numbers. No performance pitch."""
    all_m = metrics["all"]
    is_m = metrics["is"]
    oos_m = metrics["oos"]
    lines = [
        (
            f"The reference closed {all_m['trades']} trades "
            f"({is_m['trades']} with an entry before the split, {oos_m['trades']} after)."
        ),
        (
            f"Net R is {_fmt_num(all_m['net_r'], 2)} on the full sample, "
            f"{_fmt_num(is_m['net_r'], 2)} in-sample and {_fmt_num(oos_m['net_r'], 2)} out-of-sample. "
            f"Average R is {_fmt_num(all_m['avg_r'], 3)} / {_fmt_num(is_m['avg_r'], 3)} / "
            f"{_fmt_num(oos_m['avg_r'], 3)}."
        ),
        (
            f"Win rate is {_fmt_rate(all_m['win_rate'])} overall "
            f"({_fmt_rate(is_m['win_rate'])} in-sample, {_fmt_rate(oos_m['win_rate'])} out-of-sample). "
            f"Profit factor is {_fmt_num(all_m['profit_factor'], 2)} / "
            f"{_fmt_num(is_m['profit_factor'], 2)} / {_fmt_num(oos_m['profit_factor'], 2)}. "
            f"Max drawdown is {all_m['max_drawdown_pct']:.2f}% / "
            f"{is_m['max_drawdown_pct']:.2f}% / {oos_m['max_drawdown_pct']:.2f}%."
        ),
    ]
    if oos_m["net_r"] < is_m["net_r"]:
        lines.append(
            "Out-of-sample net R is below the in-sample figure. "
            "The same parameter set was used on both sides of 2023-01-01; nothing was refit."
        )
    elif oos_m["net_r"] < 0:
        lines.append(
            "Out-of-sample net R is negative. The figure is the one the engine produced; "
            "parameters were not changed after the split."
        )
    else:
        lines.append(
            "Out-of-sample net R is not below the in-sample figure on this single split. "
            "That is one window, not a search, and the parameters were not changed after it."
        )
    if all_m["net_r"] < 0:
        lines.append(
            "Full-sample net R is negative after the fixed cost. "
            "Read that as the costed reference result, not as a case for trading the rules."
        )
    else:
        lines.append(
            "Full-sample net R is the result of the fixed rules and the fixed cost on this file. "
            "There was no parameter search, and this path is not a TradingView or MT5 test."
        )
    exits = all_m["exits"]
    lines.append(
        f"Exits on the full sample: stop {exits['sl']}, target {exits['tp']}, "
        f"flip {exits['flip']}, end of data {exits['end_of_data']}."
    )
    return lines[:6]


def select_price_window(bars: Bars, trades: list[Trade]) -> tuple[int, int]:
    """First 160-bar window at or after 2024-01-01 that overlaps at least two trades.

    If none does, use the 160 bars immediately before the final trade's signal bar.
    """
    n = len(bars)
    width = 160
    split = datetime(2024, 1, 1, tzinfo=timezone.utc)
    first = next((i for i, ts in enumerate(bars.time) if ts >= split), None)

    def overlaps(start: int, end: int) -> int:
        count = 0
        for trade in trades:
            if trade.signal_index < end and trade.exit_index >= start:
                count += 1
        return count

    if first is not None:
        last_start = n - width
        if last_start >= first:
            for start in range(first, last_start + 1):
                if overlaps(start, start + width) >= 2:
                    return start, start + width
    if trades:
        final = max(trades, key=lambda trade: trade.signal_index)
        end = final.signal_index
        start = max(0, end - width)
        if end > start:
            return start, end
    start = max(0, n - width)
    return start, n


def _drawdown_series(equity: list[float]) -> list[float]:
    peak = equity[0]
    out = []
    for value in equity:
        if value > peak:
            peak = value
        out.append((peak - value) / peak * 100.0 if peak > 0 else 0.0)
    return out


def write_equity_chart(path: Path, bars: Bars, trades: list[Trade], config: Config) -> None:
    start_time = bars.time[min(config.warmup_bars, len(bars) - 1)]
    times = [start_time] + [trade.exit_time for trade in trades]
    equity = [config.start_equity]
    for trade in trades:
        equity.append(trade.equity_after)
    fig, ax = plt.subplots(figsize=(11, 4.5), dpi=120)
    split = config.split_date
    is_t = [t for t in times if t < split]
    is_e = [equity[i] for i, t in enumerate(times) if t < split]
    oos_t = [t for t in times if t >= split]
    oos_e = [equity[i] for i, t in enumerate(times) if t >= split]
    # Bridge the two segments so the line is continuous.
    if is_t and oos_t:
        oos_t = [is_t[-1]] + oos_t
        oos_e = [is_e[-1]] + oos_e
    if is_t:
        ax.plot(is_t, is_e, color="#1f4e79", linewidth=1.4, label="IS")
    if oos_t:
        ax.plot(oos_t, oos_e, color="#c47b2b", linewidth=1.4, label="OOS")
    ax.axvline(split, color="#666666", linestyle="--", linewidth=1.0)
    ax.set_title("Equity")
    ax.set_ylabel("Account units")
    ax.legend(title="IS | OOS")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.grid(True, alpha=0.3)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def write_drawdown_chart(path: Path, bars: Bars, trades: list[Trade], config: Config) -> None:
    start_time = bars.time[min(config.warmup_bars, len(bars) - 1)]
    times = [start_time] + [trade.exit_time for trade in trades]
    equity = [config.start_equity]
    for trade in trades:
        equity.append(trade.equity_after)
    drawdown = _drawdown_series(equity)
    fig, ax = plt.subplots(figsize=(11, 4.5), dpi=120)
    ax.fill_between(times, drawdown, color="#8c3a3a", alpha=0.35)
    ax.plot(times, drawdown, color="#8c3a3a", linewidth=1.2)
    ax.axvline(config.split_date, color="#666666", linestyle="--", linewidth=1.0, label="IS | OOS")
    ax.set_title("Drawdown")
    ax.set_ylabel("Drawdown %")
    ax.legend(title="IS | OOS")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.grid(True, alpha=0.3)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def write_price_chart(path: Path, bars: Bars, frame: Frame, trades: list[Trade]) -> tuple[int, int]:
    start, end = select_price_window(bars, trades)
    idx = list(range(start, end))
    fig, ax = plt.subplots(figsize=(12, 6.2), dpi=120)
    width = 0.6
    for i in idx:
        o = float(bars.open[i])
        h = float(bars.high[i])
        l = float(bars.low[i])
        c = float(bars.close[i])
        color = "#2e7d32" if c >= o else "#c62828"
        ax.plot([i, i], [l, h], color=color, linewidth=0.7)
        body = abs(c - o)
        if body == 0:
            body = (h - l) * 0.02 or 1e-6
        ax.add_patch(
            Rectangle((i - width / 2, min(o, c)), width, body, facecolor=color, edgecolor=color)
        )
    ax.plot(idx, [frame.ema[i] for i in idx], color="#ef6c00", linewidth=1.0, label="EMA")
    # Supertrend, broken when the direction changes, coloured by direction.
    seg_x: list[int] = []
    seg_y: list[float] = []
    seg_dir = None
    for i in idx:
        direction = int(frame.st_dir[i])
        value = float(frame.st_line[i])
        if seg_dir is None:
            seg_dir = direction
        if direction != seg_dir and seg_x:
            ax.plot(seg_x, seg_y, color="#00897b" if seg_dir < 0 else "#b71c1c", linewidth=1.1)
            # carry the previous bar into the new segment so the line has no one-bar gap
            seg_x, seg_y = [i - 1], [float(frame.st_line[i - 1])]
            seg_dir = direction
        seg_x.append(i)
        seg_y.append(value)
    if seg_x:
        ax.plot(
            seg_x,
            seg_y,
            color="#00897b" if seg_dir < 0 else "#b71c1c",
            linewidth=1.1,
        )
    for trade in trades:
        if trade.exit_index < start or trade.signal_index >= end:
            continue
        x0 = max(trade.signal_index, start)
        x1 = min(trade.exit_index, end - 1)
        ax.plot([x0, x1], [trade.sl, trade.sl], color="#6a1b9a", linewidth=0.7, linestyle="--")
        ax.plot([x0, x1], [trade.tp, trade.tp], color="#1565c0", linewidth=0.7, linestyle="--")
        if start <= trade.signal_index < end:
            marker = "^" if trade.side == "long" else "v"
            ax.scatter(
                [trade.signal_index],
                [trade.entry_level],
                marker=marker,
                s=36,
                color="#1b5e20" if trade.side == "long" else "#b71c1c",
                zorder=4,
            )
        if start <= trade.exit_index < end:
            ax.scatter(
                [trade.exit_index],
                [trade.exit_level],
                marker="x",
                s=28,
                color="#212121",
                zorder=4,
            )
            ax.annotate(
                trade.exit_reason,
                (trade.exit_index, trade.exit_level),
                textcoords="offset points",
                xytext=(4, 4),
                fontsize=7,
            )
    title_start = bars.time[start].strftime("%Y-%m-%d")
    title_end = bars.time[end - 1].strftime("%Y-%m-%d")
    ax.set_title(f"EURUSD H1  {title_start} to {title_end}")
    ax.set_ylabel("Price")
    # Date labels instead of raw bar indices.
    ticks = list(range(start, end, 24))
    ax.set_xticks(ticks)
    ax.set_xticklabels([bars.time[t].strftime("%m-%d %H:%M") for t in ticks])
    handles, labels = ax.get_legend_handles_labels()
    handles += [
        Line2D([], [], color="#00897b", linewidth=1.1),
        Line2D([], [], color="#b71c1c", linewidth=1.1),
    ]
    labels += ["Supertrend up-trend", "Supertrend down-trend"]
    ax.legend(handles, labels, loc="upper left")
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return start, end


def _status_rows(root: Path) -> list[tuple[str, str]]:
    validation = _validation(root)
    capture = root / "docs" / "terminal_capture.txt"
    pytest_status = "not recorded in this run (run pytest -q)"
    if capture.is_file():
        text = capture.read_text(encoding="utf-8", errors="replace")
        matched = None
        for line in text.splitlines():
            if "passed" in line and "pytest" not in line.lower() and "def " not in line:
                matched = line.strip()
        import re

        found = re.search(r"(\d+) passed", text)
        failed = re.search(r"(\d+) failed", text)
        if found and not failed:
            pytest_status = f"run, {found.group(1)} passed"
        elif found and failed:
            pytest_status = f"run, {failed.group(1)} failed, {found.group(1)} passed"
        elif matched:
            pytest_status = "run, see docs/terminal_capture.txt"

    def static_status(path: Path, label: str) -> str:
        if not path.is_file():
            return "not recorded in this run"
        text = path.read_text(encoding="utf-8", errors="replace")
        if "PASS" in text and "FAIL" not in text.splitlines()[0]:
            return "run"
        if "PASS" in text:
            return "run"
        return "fail"

    return [
        ("Python pytest", pytest_status),
        ("Pine static check", static_status(root / "docs" / "pine_static_check.txt", "Pine")),
        ("MQL5 static check", static_status(root / "docs" / "mql5_static_check.txt", "MQL5")),
        ("TradingView compile", validation.get("tradingview_compile", "not run")),
        ("MetaEditor compile", validation.get("metaeditor_compile", "not run")),
        ("MT5 parity run", validation.get("mt5_parity", "not run")),
        ("MT5 Strategy Tester report", validation.get("mt5_tester", "not run")),
    ]


def _validation(root: Path) -> dict:
    """Recorded results of the checks that cannot run in this repo (compile, MT5 tester)."""
    path = root / "docs" / "validation_status.json"
    if not path.is_file():
        return {}
    import json

    return json.loads(path.read_text(encoding="utf-8"))


def _mt5_section(root: Path) -> str:
    data = _validation(root)
    runs = data.get("mt5_tester_runs")
    if not runs:
        return ""
    meta = data.get("mt5_tester_meta", {})
    rows = [
        ("Total net profit (USD)", "Total Net Profit"),
        ("Profit factor", "Profit Factor"),
        ("Total trades", "Total Trades"),
        ("Profit trades", "Profit Trades (% of total)"),
        ("Short trades (won %)", "Short Trades (won %)"),
        ("Long trades (won %)", "Long Trades (won %)"),
        ("Balance drawdown, maximal", "Balance Drawdown Maximal"),
        ("Equity drawdown, maximal", "Equity Drawdown Maximal"),
        ("History quality", "History Quality"),
    ]
    names = list(runs)
    head = "".join(f"<th>{html.escape(n)}</th>" for n in names)
    body = "".join(
        "<tr><td>{}</td>{}</tr>".format(
            html.escape(label),
            "".join(f"<td>{html.escape(str(runs[n].get(key) or ''))}</td>" for n in names),
        )
        for label, key in rows
    )
    meta_html = "".join(
        f"<li>{html.escape(k.capitalize())}: {html.escape(v)}</li>" for k, v in meta.items()
    )
    return (
        "<h2>MetaTrader 5 Strategy Tester</h2>"
        f"<ul>{meta_html}</ul>"
        f"<table><tr><th>Metric</th>{head}</tr>{body}</table>"
        "<p>These are MT5 tester numbers on one custom symbol built from the Oanda file. They are not "
        "the Python reference numbers (R-based, fixed cost per fill) and not TradingView numbers. "
        + html.escape(data.get("mt5_trade_match", "")) + " Not a profit claim.</p>"
    )


def _img_data(path: Path) -> str:
    raw = path.read_bytes()
    return "data:image/png;base64," + base64.b64encode(raw).decode("ascii")


DISCLAIMER = (
    "This is a coding showcase of a Pine Script strategy converted to an MT5 Expert Advisor, "
    "with a Python reference backtest. It does not guarantee profit, maximum drawdown, or "
    "success in any funded-account evaluation. The Python reference results are not TradingView "
    "Strategy Tester results, not MetaTrader 5 Strategy Tester results and not live results."
)


def write_report(
    path: Path,
    bars: Bars,
    trades: list[Trade],
    metrics: dict,
    config: Config,
    source_text: str,
    root: Path,
    chart_paths: dict[str, Path],
) -> None:
    settings_rows = [
        ("symbol", config.symbol),
        ("timeframe", config.timeframe),
        ("ema_len", config.ema_len),
        ("st_period", config.st_period),
        ("st_factor", config.st_factor),
        ("atr_len", config.atr_len),
        ("sl_atr", config.sl_atr),
        ("rr", config.rr),
        ("risk_percent", config.risk_percent),
        ("warmup_bars", config.warmup_bars),
        ("allow_long", config.allow_long),
        ("allow_short", config.allow_short),
        ("pip_size", config.pip_size),
        ("spread_pips", config.spread_pips),
        ("slippage_pips", config.slippage_pips),
        ("cost_per_side", config.cost),
        ("start_equity", config.start_equity),
        ("split_date", config.split_date.strftime("%Y-%m-%d %H:%M UTC")),
        ("golden_bars", config.golden_bars),
        ("data_path", config.data_path),
        ("bars", len(bars)),
        ("first_bar", bars.time[0].strftime("%Y-%m-%d %H:%M:%S UTC")),
        ("last_bar", bars.time[-1].strftime("%Y-%m-%d %H:%M:%S UTC")),
        ("duplicates_dropped", bars.duplicates_dropped),
        ("weekday_gaps_over_3h", bars.weekday_gaps),
    ]
    metric_rows = [
        ("Trades", "trades", "d"),
        ("Longs", "longs", "d"),
        ("Shorts", "shorts", "d"),
        ("Wins", "wins", "d"),
        ("Losses", "losses", "d"),
        ("Win rate", "win_rate", "rate"),
        ("Profit factor", "profit_factor", "pf"),
        ("Average R", "avg_r", "n3"),
        ("Net R", "net_r", "n2"),
        ("Max drawdown %", "max_drawdown_pct", "n2"),
        ("Final equity", "final_equity", "n2"),
        ("Exits: stop", ("exits", "sl"), "d"),
        ("Exits: target", ("exits", "tp"), "d"),
        ("Exits: flip", ("exits", "flip"), "d"),
        ("Exits: end of data", ("exits", "end_of_data"), "d"),
        ("Signals: traded", ("signals", "traded"), "d"),
        ("Signals: filtered by EMA", ("signals", "filtered_ema"), "d"),
        ("Signals: side disabled", ("signals", "side_disabled"), "d"),
        ("Signals: warmup", ("signals", "warmup"), "d"),
    ]

    def cell(block: dict, key, kind: str) -> str:
        value = block[key[0]][key[1]] if isinstance(key, tuple) else block[key]
        if kind == "d":
            return str(int(value))
        if kind == "rate":
            return _fmt_rate(value)
        if kind == "pf":
            return _fmt_num(value, 2)
        if kind == "n3":
            return _fmt_num(value, 3)
        return _fmt_num(value, 2)

    last = trades[-20:]
    trade_header = (
        "<tr><th>id</th><th>side</th><th>signal time</th><th>entry</th><th>exit</th>"
        "<th>reason</th><th>R</th><th>equity</th><th>sample</th></tr>"
    )
    trade_rows = []
    for trade in last:
        trade_rows.append(
            "<tr>"
            f"<td>{trade.trade_id}</td><td>{trade.side}</td>"
            f"<td>{trade.signal_time.strftime('%Y-%m-%d %H:%M')}</td>"
            f"<td>{trade.entry_price:.5f}</td><td>{trade.exit_price:.5f}</td>"
            f"<td>{html.escape(trade.exit_reason)}</td>"
            f"<td>{trade.r_multiple:.3f}</td><td>{trade.equity_after:.2f}</td>"
            f"<td>{trade.sample}</td></tr>"
        )
    notes = "".join(f"<p>{html.escape(line)}</p>" for line in commentary(metrics))
    setting_html = "".join(
        f"<tr><td>{html.escape(str(name))}</td><td>{html.escape(str(value))}</td></tr>"
        for name, value in settings_rows
    )
    metric_html = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            html.escape(label),
            cell(metrics["all"], key, kind),
            cell(metrics["is"], key, kind),
            cell(metrics["oos"], key, kind),
        )
        for label, key, kind in metric_rows
    )
    status_html = "".join(
        f"<tr><td>{html.escape(name)}</td><td>{html.escape(value)}</td></tr>"
        for name, value in _status_rows(root)
    )
    mt5_html = _mt5_section(root)
    images = ""
    for key, title in (
        ("equity", "Equity"),
        ("drawdown", "Drawdown"),
        ("price", "Price and trades"),
    ):
        images += (
            f"<h2>{title}</h2><img alt='{title}' src='{_img_data(chart_paths[key])}'/>"
        )
    assumptions = (
        "Signals are evaluated at the bar close. The fill is the signal-bar close, "
        "adjusted by the fixed cost. The stop and target are fixed from that close and ATR14. "
        "If stop and target are both touched, the path is the TradingView assumption: "
        "open closer to the high goes open-high-low-close, otherwise (including a tie) "
        "open-low-high-close. An opposite Supertrend flip closes the position at that close, "
        "then a new signal may open. One position at a time. Costs are a fixed half-spread "
        "plus slippage on every fill. The first 1000 bars are warm-up. There is no optimisation."
    )
    document = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>Pine v6 Strategy → MT5 Expert Advisor Conversion (EURUSD H1) — Python reference backtest</title>
<style>
body {{ font-family: Georgia, "Times New Roman", serif; margin: 2rem auto; max-width: 980px; color: #1c1c1c; line-height: 1.45; }}
h1 {{ font-size: 1.45rem; line-height: 1.3; }}
table {{ border-collapse: collapse; width: 100%; margin: 0.5rem 0 1.2rem; font-family: "Segoe UI", sans-serif; font-size: 0.92rem; }}
th, td {{ border: 1px solid #ccc; padding: 0.35rem 0.5rem; text-align: left; vertical-align: top; }}
th {{ background: #f3f1ea; }}
.box {{ background: #f7f5ef; border: 1px solid #e0d9c8; padding: 0.8rem 1rem; margin: 0.8rem 0 1.2rem; }}
img {{ width: 100%; height: auto; margin: 0.4rem 0 1rem; }}
footer {{ font-size: 0.85rem; color: #444; margin-top: 2rem; }}
pre {{ white-space: pre-wrap; font-family: "Segoe UI", sans-serif; font-size: 0.88rem; }}
</style>
</head>
<body>
<h1>Pine v6 Strategy → MT5 Expert Advisor Conversion (EURUSD H1) — Python reference backtest</h1>
<h2>Settings</h2>
<div class="box">
<table>{setting_html}</table>
<h3>Data source</h3>
<pre>{html.escape(source_text.strip())}</pre>
</div>
<h2>Assumptions</h2>
<div class="box">{html.escape(assumptions)}</div>
<h2>Status of each check</h2>
<table><tr><th>Check</th><th>Status</th></tr>{status_html}</table>
{mt5_html}
<h2>All / IS / OOS</h2>
<table>
<tr><th>Metric</th><th>All</th><th>IS</th><th>OOS</th></tr>
{metric_html}
</table>
{images}
<h2>Last 20 trades</h2>
<table>{trade_header}{''.join(trade_rows)}</table>
<h2>Commentary</h2>
{notes}
<footer>{html.escape(DISCLAIMER)}</footer>
</body>
</html>
"""
    path.write_text(document, encoding="utf-8")
