"""Compare an MT5 journal of PARITY lines with outputs/golden_bars.csv.

Run it on the Experts log of an MT5 Strategy Tester run with InpLogSignals=true.
A journal made from the golden file itself only tests the format and the logic.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reference.parity import compare_rows, format_report, load_golden, parse_parity_lines, read_text_auto


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Diff PARITY journal lines against golden_bars.csv")
    parser.add_argument("--journal", required=True)
    parser.add_argument("--golden", required=True)
    parser.add_argument("--time-shift-hours", type=float, default=0.0)
    parser.add_argument("--tol", type=float, default=1e-5)
    args = parser.parse_args(argv)
    journal_path = Path(args.journal)
    golden_path = Path(args.golden)
    if not journal_path.is_file():
        print(f"journal not found: {journal_path}", file=sys.stderr)
        return 2
    if not golden_path.is_file():
        print(f"golden file not found: {golden_path}", file=sys.stderr)
        return 2
    try:
        golden = load_golden(golden_path)
        journal = parse_parity_lines(
            read_text_auto(journal_path), time_shift_hours=args.time_shift_hours
        )
        result = compare_rows(golden, journal, args.tol)
    except Exception as exc:
        print(f"compare failed: {exc}", file=sys.stderr)
        return 2
    print(format_report(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
