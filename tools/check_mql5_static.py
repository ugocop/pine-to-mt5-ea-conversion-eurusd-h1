"""Static checks for the MQL5 port. This is not a MetaEditor compile."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REQUIRED_FILES = [
    "mql5/Experts/PineSupertrendEA.mq5",
    "mql5/Include/PineSupertrendEA/Indicators.mqh",
    "mql5/Include/PineSupertrendEA/Signals.mqh",
    "mql5/Include/PineSupertrendEA/Sizing.mqh",
    "mql5/Include/PineSupertrendEA/Execution.mqh",
    "mql5/Include/PineSupertrendEA/ParityLog.mqh",
]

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

MQL_DEFAULTS = {
    "InpEmaLen": 200,
    "InpStPeriod": 10,
    "InpStFactor": 3.0,
    "InpAtrLen": 14,
    "InpSlAtr": 1.5,
    "InpRR": 2.0,
    "InpRiskPercent": 1.0,
    "InpWarmupBars": 1000,
    "InpAllowLong": True,
    "InpAllowShort": True,
}

FORBIDDEN_CALLS = ("iATR(", "iMA(", "iCustom(", "iBands(", "iRSI(", "iMACD(", "Sleep(", "WebRequest(")


def _strip_code(text: str) -> str:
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
        if text[i] in ('"', "'"):
            quote = text[i]
            i += 1
            while i < n and text[i] != quote:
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


def _balanced(code: str) -> list[str]:
    opening = {"(": ")", "{": "}", "[": "]"}
    closing = {v: k for k, v in opening.items()}
    stack = []
    for ch in code:
        if ch in opening:
            stack.append(ch)
        elif ch in closing:
            if not stack or stack[-1] != closing[ch]:
                return [f"unbalanced {ch}"]
            stack.pop()
    if stack:
        return ["unbalanced " + "".join(stack)]
    return []


def _call_args(text: str, open_paren: int) -> list[str]:
    depth = 0
    buf: list[str] = []
    args: list[str] = []
    i = open_paren + 1
    while i < len(text):
        ch = text[i]
        if ch == "(":
            depth += 1
            buf.append(ch)
        elif ch == ")":
            if depth == 0:
                args.append("".join(buf).strip())
                return args
            depth -= 1
            buf.append(ch)
        elif ch == "," and depth == 0:
            args.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
        i += 1
    return args


def _parse_value(token: str):
    token = token.strip().rstrip(",")
    if len(token) >= 2 and token[0] == '"' and token[-1] == '"':
        return token[1:-1]
    lower = token.lower()
    if lower == "true":
        return True
    if lower == "false":
        return False
    if "." in token:
        return float(token)
    return int(token)


def check_root(root: Path) -> list[str]:
    errors = []
    texts = []
    for rel in REQUIRED_FILES:
        path = root / rel
        if not path.is_file():
            errors.append(f"missing {rel}")
            continue
        text = path.read_text(encoding="utf-8")
        texts.append((rel, text))
        code = _strip_code(text)
        for err in _balanced(code):
            errors.append(f"{rel}: {err}")
        for line_no, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("input ") and not stripped.endswith(";"):
                errors.append(f"{rel}:{line_no} input line does not end with ';'")
        for match in re.finditer(r'#include\s*[<"]([^>"]+)[>"]', text):
            name = match.group(1)
            if name == "Trade/Trade.mqh":
                continue
            candidate = root / "mql5" / "Include" / name
            if not candidate.is_file():
                errors.append(f"{rel} include not found: {name}")
    blob = "\n".join(text for _, text in texts)
    code_blob = "\n".join(_strip_code(text) for _, text in texts)
    for name in ("OnInit", "OnDeinit", "OnTick"):
        if not re.search(rf"\b{name}\s*\(", blob):
            errors.append(f"{name} is not defined")
    for token in FORBIDDEN_CALLS:
        if token in code_blob:
            errors.append(f"forbidden call {token}")
    if "#import" in blob:
        errors.append("forbidden #import")
    if "CopyRates(" not in blob:
        errors.append("CopyRates( is missing")
    if re.search(r"\bi(?:Close|High|Low)\s*\(", code_blob):
        # Any of these with a literal 0 shift is a forming-bar read.
        for match in re.finditer(r"\bi(?:Close|High|Low)\s*\(", code_blob):
            args = _call_args(code_blob, match.end() - 1)
            if len(args) >= 3 and args[2].strip() == "0":
                errors.append("signal code reads shift 0 via iClose/iHigh/iLow")
                break
    for match in re.finditer(r"\bCopyRates\s*\(", code_blob):
        args = _call_args(code_blob, match.end() - 1)
        if len(args) < 3:
            errors.append("CopyRates( is missing a start position")
            continue
        start = args[2].strip()
        if not re.fullmatch(r"\d+", start) or int(start) < 1:
            errors.append(f"CopyRates start position must be >= 1, got {start}")
    found = {}
    for name, raw in re.findall(
        r"^\s*input\s+\w+\s+(Inp\w+)\s*=\s*([^;]+);",
        blob,
        flags=re.M,
    ):
        found[name] = _parse_value(raw)
    for name, expected in MQL_DEFAULTS.items():
        if name not in found:
            errors.append(f"missing MQL5 input {name}")
            continue
        got = found[name]
        if isinstance(expected, bool):
            if bool(got) != expected:
                errors.append(f"{name} default {got} != {expected}")
        elif abs(float(got) - float(expected)) > 1e-9:
            errors.append(f"{name} default {got} != {expected}")
    begins = re.findall(r"//\s*PORT:begin\s+(\w+)", blob)
    ends = re.findall(r"//\s*PORT:end\s+(\w+)", blob)
    if begins != ends:
        errors.append(f"PORT begin/end mismatch: {begins} vs {ends}")
    missing = [name for name in REQUIRED_PORTS if name not in begins]
    if missing:
        errors.append("missing PORT blocks: " + ", ".join(missing))
    lowered = blob.lower()
    for word in ("martingale", "grid"):
        if word in lowered:
            errors.append(f"forbidden word {word}")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Static checks for the MQL5 sources")
    parser.add_argument("--root", default=None, help="Directory that contains mql5/")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else Path(__file__).resolve().parents[1]
    errors = check_root(root)
    lines = ["MQL5 static check: " + ("PASS" if not errors else "FAIL")]
    lines.append("This script is not an MQL5 compiler and does not run MetaEditor.")
    for err in errors:
        lines.append(f"- {err}")
    report = "\n".join(lines) + "\n"
    print(report, end="")
    if args.root is None:
        docs = root / "docs"
        docs.mkdir(parents=True, exist_ok=True)
        (docs / "mql5_static_check.txt").write_text(report, encoding="utf-8")
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
