"""Compare an MT5 Strategy Tester report (HTML) with outputs/trades.csv.

Entries are matched by side and entry bar (signal bar + 1 hour). Exits are compared by
bar and by reason (stop / target / flip). Usage:
  python tools/compare_mt5_trades.py outputs/mt5/mt5_tester_report_1min_ohlc.htm
"""
from __future__ import annotations

import csv
import datetime as dt
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_deals(path: Path) -> list[list[str]]:
    raw = path.read_bytes()
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8", "replace")
    text = text[text.index("Deals"):]
    out = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", text, re.S):
        cells = [re.sub(r"<[^>]+>", "", c).replace("&nbsp;", " ").strip()
                 for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) >= 13 and re.match(r"\d{4}\.\d\d\.\d\d", cells[0]) and cells[3] in ("buy", "sell"):
            out.append(cells)
    return out


def pairs(path: Path) -> list[dict]:
    deals = read_deals(path)
    fmt = "%Y.%m.%d %H:%M:%S"
    res = []
    for k in range(0, len(deals) - 1, 2):
        a, b = deals[k], deals[k + 1]
        if a[4] != "in" or b[4] != "out":
            raise SystemExit(f"unexpected deal order at row {k}")
        comment = b[12]
        reason = "sl" if comment.startswith("sl") else "tp" if comment.startswith("tp") else "flip"
        res.append({
            "side": "long" if a[3] == "buy" else "short",
            "entry": dt.datetime.strptime(a[0], fmt).replace(minute=0, second=0),
            "exit": dt.datetime.strptime(b[0], fmt),
            "reason": reason,
        })
    return res


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    mt5 = pairs(Path(sys.argv[1]))
    with (ROOT / "outputs" / "trades.csv").open(encoding="utf-8") as fh:
        py = list(csv.DictReader(fh))
    n = min(len(py), len(mt5))
    entry = same_bar = reason = both = 0
    for a, b in zip(py, mt5):
        pe = dt.datetime.strptime(a["signal_time"], "%Y-%m-%d %H:%M:%S") + dt.timedelta(hours=1)
        px = dt.datetime.strptime(a["exit_time"], "%Y-%m-%d %H:%M:%S")
        entry += a["side"] == b["side"] and pe == b["entry"]
        sb = b["exit"].replace(minute=0, second=0) == px
        same_bar += sb
        reason += a["exit_reason"] == b["reason"]
        both += sb and a["exit_reason"] == b["reason"]
    print(f"python trades: {len(py)}  mt5 trades: {len(mt5)}")
    print(f"entry side+bar match: {entry}/{n}")
    print(f"exit in the same bar: {same_bar}/{n}")
    print(f"exit reason match: {reason}/{n}")
    print(f"exit same bar and same reason: {both}/{n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
