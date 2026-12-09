"""Write an MT5 bar-import file from data/EURUSD_H1.csv.

The column layout follows MT5's own bar export. The import itself has not
been tested in this build.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reference.data import load_bars


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export the CSV as an MT5 bar-import file")
    parser.add_argument("--csv", default="data/EURUSD_H1.csv")
    parser.add_argument("--out", default="outputs/EURUSD_H1_mt5_import.csv")
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    csv_path = Path(args.csv)
    out_path = Path(args.out)
    if not csv_path.is_absolute():
        csv_path = root / csv_path
    if not out_path.is_absolute():
        out_path = root / out_path
    bars = load_bars(csv_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    header = "\t".join(
        ["<DATE>", "<TIME>", "<OPEN>", "<HIGH>", "<LOW>", "<CLOSE>", "<TICKVOL>", "<VOL>", "<SPREAD>"]
    )
    lines = [header]
    for i, ts in enumerate(bars.time):
        lines.append(
            "\t".join(
                [
                    ts.strftime("%Y.%m.%d"),
                    ts.strftime("%H:%M:%S"),
                    f"{bars.open[i]:.6f}",
                    f"{bars.high[i]:.6f}",
                    f"{bars.low[i]:.6f}",
                    f"{bars.close[i]:.6f}",
                    str(int(bars.tick_volume[i])),
                    "0",
                    "0",
                ]
            )
        )
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {out_path} ({len(bars)} bars). Import into MT5 has not been tested.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
