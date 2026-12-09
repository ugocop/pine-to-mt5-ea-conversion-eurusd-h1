"""Golden bar file and the journal compare used by tools/compare_parity.py.

The compare is a format and logic check. It does not read an MT5 result
unless the caller passes a journal file produced outside this build.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from reference.config import Config
from reference.data import Bars
from reference.indicators import is_na
from reference.strategy import Frame

GOLDEN_COLUMNS = [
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


def _fmt_price(value: float) -> str:
    return f"{float(value):.6f}"


def write_golden_bars(path: str | Path, bars: Bars, frame: Frame, config: Config) -> int:
    """Write the last `golden_bars` bars. Returns the number of data rows."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = len(bars)
    count = min(config.golden_bars, n)
    start = n - count
    lines = [",".join(GOLDEN_COLUMNS)]
    for i in range(start, n):
        sl_text = "" if is_na(frame.sl[i]) or int(frame.signal[i]) == 0 else _fmt_price(frame.sl[i])
        tp_text = "" if is_na(frame.tp[i]) or int(frame.signal[i]) == 0 else _fmt_price(frame.tp[i])
        row = [
            bars.time[i].strftime("%Y-%m-%d %H:%M"),
            _fmt_price(bars.close[i]),
            _fmt_price(frame.ema[i]),
            _fmt_price(frame.atr14[i]),
            _fmt_price(frame.atr_st[i]),
            _fmt_price(frame.st_line[i]),
            str(int(frame.st_dir[i])),
            str(int(frame.flip[i])),
            str(int(frame.signal[i])),
            sl_text,
            tp_text,
        ]
        lines.append(",".join(row))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return count


def read_text_auto(path: Path) -> str:
    """UTF-8, or UTF-16 when a BOM or NUL bytes say the journal was saved that way."""
    raw = path.read_bytes()
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16")
    if b"\x00" in raw[:200]:
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig")


def _parse_time(text: str) -> datetime:
    text = text.strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise ValueError(f"unrecognised PARITY time {text!r}")


def parse_parity_lines(text: str, time_shift_hours: float = 0.0) -> list[dict]:
    """Pull PARITY payloads out of a journal. Prefixes before the token are ignored."""
    rows = []
    shift = timedelta(hours=time_shift_hours)
    for line in text.splitlines():
        idx = line.find("PARITY,")
        if idx < 0:
            continue
        payload = line[idx + len("PARITY,") :]
        parts = payload.split(",")
        if len(parts) < 9:
            raise ValueError(f"PARITY line has {len(parts)} fields, expected at least 9: {line}")
        while len(parts) < 11:
            parts.append("")
        stamp = _parse_time(parts[0]) + shift
        rows.append(
            {
                "time": stamp.strftime("%Y-%m-%d %H:%M"),
                "close": float(parts[1]),
                "ema": float(parts[2]),
                "atr14": float(parts[3]),
                "atr_st": float(parts[4]),
                "st_line": float(parts[5]),
                "st_dir": int(float(parts[6])),
                "flip": int(float(parts[7])),
                "signal": int(float(parts[8])),
                "sl": parts[9].strip(),
                "tp": parts[10].strip(),
            }
        )
    return rows


def load_golden(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        raise ValueError(f"golden file is empty: {path}")
    header = lines[0].split(",")
    if header != GOLDEN_COLUMNS:
        raise ValueError(
            f"golden header is {header}, expected {GOLDEN_COLUMNS}"
        )
    rows = []
    for line in lines[1:]:
        parts = line.split(",")
        if len(parts) < 11:
            while len(parts) < 11:
                parts.append("")
        rows.append(
            {
                "time": parts[0],
                "close": float(parts[1]),
                "ema": float(parts[2]),
                "atr14": float(parts[3]),
                "atr_st": float(parts[4]),
                "st_line": float(parts[5]),
                "st_dir": int(parts[6]),
                "flip": int(parts[7]),
                "signal": int(parts[8]),
                "sl": parts[9].strip(),
                "tp": parts[10].strip(),
            }
        )
    return rows


def compare_rows(golden: list[dict], journal: list[dict], tol: float) -> dict:
    """Match on time. Prices within tol; direction, flip and signal exact."""
    by_time: dict[str, dict] = {}
    for row in journal:
        by_time.setdefault(row["time"], row)
    mismatches = []
    compared = 0
    missing = 0
    price_fields = ("close", "ema", "atr14", "atr_st", "st_line")
    for row in golden:
        other = by_time.get(row["time"])
        if other is None:
            missing += 1
            continue
        compared += 1
        problems = []
        for field in price_fields:
            if abs(row[field] - other[field]) > tol:
                problems.append(
                    f"{field}: golden={row[field]:.6f} journal={other[field]:.6f}"
                )
        for field in ("st_dir", "flip", "signal"):
            if int(row[field]) != int(other[field]):
                problems.append(f"{field}: golden={row[field]} journal={other[field]}")
        for field in ("sl", "tp"):
            g = row[field]
            j = other[field]
            if g == "" and j == "":
                continue
            if g == "" or j == "":
                problems.append(f"{field}: golden={g!r} journal={j!r}")
                continue
            if abs(float(g) - float(j)) > tol:
                problems.append(f"{field}: golden={g} journal={j}")
        if problems:
            mismatches.append(f"{row['time']} " + "; ".join(problems))
    present_ratio = (compared / len(golden)) if golden else 1.0
    ok = present_ratio >= 0.95 and len(mismatches) == 0
    return {
        "ok": ok,
        "golden_rows": len(golden),
        "compared": compared,
        "missing": missing,
        "mismatches": mismatches,
        "present_ratio": present_ratio,
    }


def format_report(result: dict) -> str:
    lines = [
        f"rows compared: {result['compared']}",
        f"rows missing: {result['missing']}",
        f"golden rows: {result['golden_rows']}",
        f"mismatches: {len(result['mismatches'])}",
        f"present: {result['present_ratio']:.1%}",
    ]
    if result["mismatches"]:
        lines.append("first mismatches:")
        for item in result["mismatches"][:10]:
            lines.append(f"  {item}")
    if result["ok"]:
        lines.append("PASS: at least 95% of golden rows are present and none mismatch")
    else:
        if result["present_ratio"] < 0.95:
            lines.append(
                "FAIL: fewer than 95% of golden rows are present in the journal"
            )
        if result["mismatches"]:
            lines.append("FAIL: mismatched rows (prices, direction, flip or signal)")
    return "\n".join(lines)
