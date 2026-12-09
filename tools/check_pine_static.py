"""Static checks for the Pine v6 strategy. This is not a TradingView compile."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REQUIRED_PORTS = [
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
]

PINE_DEFAULTS = {
    "i_ema_len": 200,
    "i_st_period": 10,
    "i_st_factor": 3.0,
    "i_atr_len": 14,
    "i_sl_atr": 1.5,
    "i_rr": 2.0,
    "i_risk_percent": 1.0,
    "i_warmup_bars": 1000,
    "i_allow_long": True,
    "i_allow_short": True,
}


def _strip_code(text: str) -> str:
    """Drop strings and comments so bracket and index checks see code only."""
    out = []
    i = 0
    n = len(text)
    while i < n:
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            if end < 0:
                break
            out.append(" ")
            i = end + 2
            continue
        if text.startswith("//", i):
            end = text.find("\n", i)
            if end < 0:
                break
            out.append("\n")
            i = end + 1
            continue
        if text[i] == '"':
            i += 1
            while i < n and text[i] != '"':
                if text[i] == "\\":
                    i += 2
                    continue
                i += 1
            out.append('""')
            i += 1
            continue
        out.append(text[i])
        i += 1
    return "".join(out)


def _balanced(code: str, pairs: str) -> list[str]:
    opening = {pairs[i]: pairs[i + 1] for i in range(0, len(pairs), 2)}
    closing = {v: k for k, v in opening.items()}
    stack = []
    errors = []
    for ch in code:
        if ch in opening:
            stack.append(ch)
        elif ch in closing:
            if not stack or stack[-1] != closing[ch]:
                errors.append(f"unbalanced {ch}")
                break
            stack.pop()
    if stack and not errors:
        errors.append("unbalanced " + stack[-1])
    return errors


def _ports(text: str) -> tuple[list[str], list[str]]:
    begins = re.findall(r"//\s*PORT:begin\s+(\w+)", text)
    ends = re.findall(r"//\s*PORT:end\s+(\w+)", text)
    return begins, ends


def _parse_value(token: str):
    token = token.strip()
    if token in ("true", "false"):
        return token == "true"
    if "." in token:
        return float(token)
    return int(token)


def check_text(text: str) -> list[str]:
    errors = []
    lines = text.splitlines()
    if not lines or lines[0].strip() != "//@version=6":
        errors.append("first line must be //@version=6")
    if "strategy(" not in text:
        errors.append("strategy( is missing")
    if "indicator(" in text:
        errors.append("indicator( is not allowed in this strategy file")
    code = _strip_code(text)
    errors.extend(_balanced(code, "()[]"))
    for token in (
        "process_orders_on_close=true",
        "margin_long=3.33",
        "margin_short=3.33",
        "ta.supertrend(",
        "ta.atr(",
        "ta.ema(",
        "strategy.entry(",
        "strategy.close(",
        "bar_index >= i_warmup_bars",
    ):
        if token not in text:
            errors.append(f"missing {token}")
    if "lookahead_on" in text:
        errors.append("lookahead_on is not allowed")
    if "request.security" in text:
        errors.append("request.security is not allowed")
    if re.search(r"offset\s*=\s*-", code):
        errors.append("negative offset= is not allowed")
    if re.search(r"\[\s*-\d+", code):
        errors.append("negative history index is not allowed")
    exits = re.findall(r"strategy\.exit\s*\((.*?)\)", text, flags=re.S)
    if not exits:
        errors.append("strategy.exit( is missing")
    for body in exits:
        if "stop=" not in body or "limit=" not in body:
            errors.append("strategy.exit( must pass stop= and limit=")
    found = {}
    for name, raw in re.findall(
        r"^\s*(i_\w+)\s*=\s*input\.(?:int|float|bool)\(\s*([^,\n\)]+)",
        text,
        flags=re.M,
    ):
        found[name] = _parse_value(raw)
    for name, expected in PINE_DEFAULTS.items():
        if name not in found:
            errors.append(f"missing Pine input {name}")
            continue
        got = found[name]
        if isinstance(expected, bool):
            if bool(got) != expected:
                errors.append(f"{name} default {got} != {expected}")
        elif abs(float(got) - float(expected)) > 1e-9:
            errors.append(f"{name} default {got} != {expected}")
    begins, ends = _ports(text)
    if begins != ends:
        errors.append(f"PORT begin/end mismatch: {begins} vs {ends}")
    missing = [name for name in REQUIRED_PORTS if name not in begins]
    if missing:
        errors.append("missing PORT blocks: " + ", ".join(missing))
    lowered = text.lower()
    for word in ("martingale", "grid"):
        if word in lowered:
            errors.append(f"forbidden word {word}")
    return errors


def check_file(path: Path) -> list[str]:
    if not path.is_file():
        return [f"Pine file not found: {path}"]
    return check_text(path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Static checks for the Pine strategy")
    parser.add_argument("--file", default=None, help="Pine file to check")
    parser.add_argument("--root", default=None, help="Repo root used to locate the default file and docs/")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else Path(__file__).resolve().parents[1]
    path = Path(args.file) if args.file else root / "pine" / "SupertrendEMAStrategy.pine"
    errors = check_file(path)
    lines = ["Pine static check: " + ("PASS" if not errors else "FAIL")]
    lines.append("This script does not compile Pine and does not talk to TradingView.")
    for err in errors:
        lines.append(f"- {err}")
    report = "\n".join(lines) + "\n"
    print(report, end="")
    docs = root / "docs"
    # Only the real repo check overwrites the committed log.
    if args.file is None and args.root is None:
        docs.mkdir(parents=True, exist_ok=True)
        (docs / "pine_static_check.txt").write_text(report, encoding="utf-8")
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
