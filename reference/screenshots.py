"""Portfolio PNGs from the real outputs, the real PORT blocks and the captured terminal text."""

from __future__ import annotations

import json
import re
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"

DISCLAIMER = (
    "This is a coding showcase of a Pine Script strategy converted to an MT5 Expert Advisor, "
    "with a Python reference backtest. It does not guarantee profit, maximum drawdown, or "
    "success in any funded-account evaluation. The Python reference results are not TradingView "
    "Strategy Tester results, not MetaTrader 5 Strategy Tester results and not live results."
)


def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def _fmt(value, kind: str) -> str:
    if value is None:
        return "—"
    if value == "inf":
        return "∞"
    if kind == "rate":
        return f"{float(value) * 100:.1f}%"
    if kind == "n2":
        return f"{float(value):.2f}"
    if kind == "int":
        return str(int(value))
    return str(value)


def _pytest_count(capture: str) -> str:
    match = re.search(r"(\d+) passed", capture)
    return match.group(1) if match else "?"


def _strip_tail() -> str:
    path = ROOT / "docs" / "validation_status.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8")).get("strip", "")
    return "compile and MT5 tester not run"


def render_mt5_compile(dest: Path) -> None:
    """The real MetaEditor command-line compile log, drawn like the terminal capture."""
    log = (ROOT / "docs" / "mt5_metaeditor_compile_log.txt").read_text(encoding="utf-8")
    keep = [ln for ln in log.splitlines() if ln.strip() and "including C:\\Program Files\\MetaTrader 5\\MQL5\\Include\\Trade" not in ln]
    short = []
    for ln in keep:
        ln = ln.replace("C:\\Program Files\\MetaTrader 5\\MQL5\\Include\\", "Include\\")
        short.append(ln)
    lines = ["$ metaeditor64.exe /compile:MQL5\\Experts\\Showcase6\\PineSupertrendEA.mq5 /log"] + short
    render_terminal("\n".join(lines), dest)


def render_mt5_tester(dest: Path) -> None:
    """MT5 tester numbers from the report plus MT5's own balance graph for the same run."""
    data = json.loads((ROOT / "docs" / "validation_status.json").read_text(encoding="utf-8"))
    run = data["mt5_tester_runs"]["1 minute OHLC"]
    graph = Image.open(ROOT / "outputs" / "mt5" / "mt5_tester_graph_1min_ohlc.png").convert("RGB")
    width = 1600
    image = Image.new("RGB", (width, 1000), "#f6f3ec")
    draw = ImageDraw.Draw(image)
    draw.text((40, 28), "MetaTrader 5 Strategy Tester, PineSupertrendEA", font=_font(FONT_BOLD, 32), fill="#1c1c1c")
    sub = "EURUSD_OANDA custom symbol, H1, 2019.03.01 - 2024.11.30, 1 minute OHLC, 10,000 USD, risk 1%"
    draw.text((40, 78), sub, font=_font(FONT, 20), fill="#444444")
    rows = [
        ("Total net profit", f"{run['Total Net Profit']} USD"),
        ("Profit factor", run["Profit Factor"]),
        ("Total trades", run["Total Trades"]),
        ("Profit trades", run["Profit Trades (% of total)"]),
        ("Balance drawdown, maximal", run["Balance Drawdown Maximal"]),
        ("Equity drawdown, maximal", run["Equity Drawdown Maximal"]),
    ]
    y = 124
    for label, value in rows:
        draw.rectangle((40, y, 1560, y + 44), fill="#ffffff", outline="#d9d3c3")
        draw.text((60, y + 10), label, font=_font(FONT, 21), fill="#1c1c1c")
        draw.text((700, y + 10), str(value), font=_font(FONT_BOLD, 21), fill="#1c1c1c")
        y += 48
    y += 14
    draw.text((40, y), "Balance, from the MT5 report (trade number on the x axis)", font=_font(FONT_BOLD, 20), fill="#1f4e79")
    y += 34
    scale = (width - 80) / graph.width
    g = graph.resize((width - 80, int(graph.height * scale)))
    image.paste(g, (40, y))
    y += g.height + 20
    note = (
        "MT5 numbers are on one custom symbol built from the Oanda file, with a fixed 0.8 pip spread. "
        "They are not the Python reference numbers and not a profit claim. " + data.get("mt5_trade_match", "")
    )
    for line in textwrap.wrap(note, width=150):
        draw.text((40, y), line, font=_font(FONT, 16), fill="#6e6a62")
        y += 22
    image.crop((0, 0, width, min(y + 20, 1000))).save(dest)


def render_thumbnail(summary: dict, capture: str, dest: Path) -> None:
    image = Image.new("RGB", (1600, 1200), "#f6f3ec")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 1600, 92), fill="#1f4e79")
    title = _font(FONT_BOLD, 32)
    draw.text((40, 28), "Pine v6 Strategy → MT5 Expert Advisor Conversion (EURUSD H1)", font=title, fill="white")

    sub = _font(FONT, 20)
    draw.text((40, 112), "EURUSD H1  ·  same rules in three places", font=sub, fill="#333333")

    boxes = [
        (48, "Pine v6 strategy"),
        (588, "MQL5 EA"),
        (1128, "Python reference"),
    ]
    box_font = _font(FONT_BOLD, 22)
    for x, label in boxes:
        draw.rounded_rectangle((x, 168, x + 400, 268), radius=12, fill="white", outline="#1f4e79", width=3)
        tw = draw.textlength(label, font=box_font)
        draw.text((x + (400 - tw) / 2, 200), label, font=box_font, fill="#1f4e79")
    arrow = _font(FONT_BOLD, 36)
    draw.text((470, 196), "→", font=arrow, fill="#1f4e79")
    draw.text((1010, 196), "←", font=arrow, fill="#1f4e79")

    metrics = summary["metrics"]
    rows = [
        ("Net R", "net_r", "n2"),
        ("Trades", "trades", "int"),
        ("Win rate", "win_rate", "rate"),
        ("Profit factor", "profit_factor", "n2"),
        ("Max drawdown %", "max_drawdown_pct", "n2"),
        ("Final equity", "final_equity", "n2"),
    ]
    table_top = 310
    row_h = 64
    cols = [40, 460, 820, 1180]
    headers = ["", "All", "IS", "OOS"]
    head_font = _font(FONT_BOLD, 24)
    cell_font = _font(FONT, 24)
    draw.rectangle((40, table_top, 1560, table_top + row_h), fill="#1f4e79")
    for x, label in zip(cols, headers):
        draw.text((x + 24, table_top + 16), label, font=head_font, fill="white")
    for i, (label, key, kind) in enumerate(rows):
        y = table_top + row_h * (i + 1)
        bg = "#ffffff" if i % 2 == 0 else "#efeae0"
        draw.rectangle((40, y, 1560, y + row_h), fill=bg)
        values = [
            label,
            _fmt(metrics["all"][key], kind),
            _fmt(metrics["is"][key], kind),
            _fmt(metrics["oos"][key], kind),
        ]
        for x, text in zip(cols, values):
            draw.text((x + 24, y + 16), text, font=cell_font, fill="#1c1c1c")

    n = _pytest_count(capture)
    strip = f"pytest {n} passed  ·  Pine v6 compile OK  ·  {_strip_tail()}"
    draw.rectangle((40, 1048, 1560, 1112), fill="#1f4e79")
    strip_font = _font(FONT_BOLD, 20)
    draw.text((60, 1068), strip, font=strip_font, fill="white")
    small = _font(FONT, 15)
    wrapped = textwrap.wrap(DISCLAIMER, width=150)
    y = 1130
    for line in wrapped:
        draw.text((40, y), line, font=small, fill="#6e6a62")
        y += 20
    dest.parent.mkdir(parents=True, exist_ok=True)
    image.save(dest)


def render_stacked_charts(price: Path, equity: Path, dest: Path) -> None:
    top = Image.open(price).convert("RGB")
    bottom = Image.open(equity).convert("RGB")
    width = max(top.width, bottom.width)
    def fit(img: Image.Image) -> Image.Image:
        if img.width == width:
            return img
        height = int(img.height * width / img.width)
        return img.resize((width, height), Image.Resampling.LANCZOS)
    top, bottom = fit(top), fit(bottom)
    gap = 16
    canvas = Image.new("RGB", (width, top.height + gap + bottom.height), "white")
    canvas.paste(top, (0, 0))
    canvas.paste(bottom, (0, top.height + gap))
    dest.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(dest)


def _extract(text: str, name: str) -> str:
    match = re.search(rf"//\s*PORT:begin\s+{name}\s*\n(.*?)//\s*PORT:end\s+{name}", text, re.S)
    if not match:
        raise RuntimeError(f"PORT block {name} not found")
    return match.group(1).strip("\n")


def render_side_by_side(dest: Path) -> None:
    pine = (ROOT / "pine" / "SupertrendEMAStrategy.pine").read_text(encoding="utf-8")
    mql = "\n".join(path.read_text(encoding="utf-8") for path in sorted((ROOT / "mql5").rglob("*.mq*")))
    names = ("supertrend", "signal", "sl_tp")
    font = _font(MONO, 15)
    title_font = _font(FONT_BOLD, 22)
    label_font = _font(FONT_BOLD, 16)
    # Measure.
    sections = []
    max_left = 40
    max_right = 40
    for name in names:
        left = _extract(pine, name).splitlines() or [""]
        right = _extract(mql, name).splitlines() or [""]
        sections.append((name, left, right))
        max_left = max(max_left, *(len(line) for line in left))
        max_right = max(max_right, *(len(line) for line in right))
    char_w = font.getlength("M")
    line_h = 20
    pad = 28
    col_w = int(max(max_left, 24) * char_w) + pad * 2
    right_w = int(max_right * char_w) + pad * 2
    width = col_w + right_w + 24
    height = 70
    for _, left, right in sections:
        height += 36 + max(len(left), len(right)) * line_h + 18
    image = Image.new("RGB", (width, height), "#1e1e1e")
    draw = ImageDraw.Draw(image)
    draw.text((pad, 18), "Pine v6 (TradingView)", font=title_font, fill="#d7ba7d")
    draw.text((col_w + 12, 18), "MQL5 (MetaTrader 5)", font=title_font, fill="#9cdcfe")
    y = 64
    for name, left, right in sections:
        rows = max(len(left), len(right))
        block_h = 28 + rows * line_h
        draw.rectangle((12, y, col_w - 8, y + block_h), fill="#252526")
        draw.rectangle((col_w + 8, y, width - 12, y + block_h), fill="#252526")
        draw.text((pad, y + 4), name, font=label_font, fill="#c586c0")
        draw.text((col_w + pad, y + 4), name, font=label_font, fill="#c586c0")
        for i in range(rows):
            if i < len(left):
                draw.text((pad, y + 26 + i * line_h), left[i], font=font, fill="#d4d4d4")
            if i < len(right):
                draw.text((col_w + pad, y + 26 + i * line_h), right[i], font=font, fill="#d4d4d4")
        y += block_h + 16
    dest.parent.mkdir(parents=True, exist_ok=True)
    image.save(dest)


def render_terminal(capture: str, dest: Path) -> None:
    font = _font(MONO, 18)
    lines = capture.splitlines() or [""]
    char_w = font.getlength("M")
    line_h = 24
    width = int(max(len(line) for line in lines) * char_w) + 48
    width = max(width, 1100)
    height = 36 + len(lines) * line_h + 24
    image = Image.new("RGB", (width, height), "#1a1d21")
    draw = ImageDraw.Draw(image)
    y = 20
    for line in lines:
        color = "#9ece6a" if line.startswith("$") else "#e6e6e6"
        draw.text((24, y), line, font=font, fill=color)
        y += line_h
    dest.parent.mkdir(parents=True, exist_ok=True)
    image.save(dest)


def render_all() -> None:
    summary = json.loads((ROOT / "outputs" / "summary.json").read_text(encoding="utf-8"))
    capture = (ROOT / "docs" / "terminal_capture.txt").read_text(encoding="utf-8")
    out = ROOT / "docs" / "screenshots"
    render_thumbnail(summary, capture, out / "01_thumbnail_conversion_metrics.png")
    render_stacked_charts(
        ROOT / "outputs" / "price_trades.png",
        ROOT / "outputs" / "equity.png",
        out / "02_chart_price_trades_equity.png",
    )
    render_side_by_side(out / "03_pine_vs_mql5_side_by_side.png")
    render_terminal(capture, out / "04_terminal_run_pytest_checks.png")
    if (ROOT / "docs" / "mt5_metaeditor_compile_log.txt").is_file():
        render_mt5_compile(out / "07_mt5_metaeditor_compile.png")
    if (ROOT / "docs" / "validation_status.json").is_file():
        render_mt5_tester(out / "08_mt5_strategy_tester.png")


if __name__ == "__main__":
    render_all()
