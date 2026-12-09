"""Load and validate config.yaml."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import yaml


class ConfigError(Exception):
    """Invalid configuration. Callers should stop before writing a report."""


@dataclass
class Config:
    ema_len: int
    st_period: int
    st_factor: float
    atr_len: int
    sl_atr: float
    rr: float
    risk_percent: float
    warmup_bars: int
    allow_long: bool
    allow_short: bool
    data_path: str
    symbol: str
    timeframe: str
    pip_size: float
    spread_pips: float
    slippage_pips: float
    start_equity: float
    split_date: datetime
    output_dir: str
    golden_bars: int
    config_path: str = ""

    @property
    def cost(self) -> float:
        """Price distance charged on each fill (half spread + slippage)."""
        return (self.spread_pips / 2.0 + self.slippage_pips) * self.pip_size


def _as_bool(value, key: str) -> bool:
    if isinstance(value, bool):
        return value
    raise ConfigError(f"{key} must be true or false, got {value!r}")


def _as_int(value, key: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{key} must be an integer, got {value!r}")
    if isinstance(value, float) and not value.is_integer():
        raise ConfigError(f"{key} must be an integer, got {value!r}")
    return int(value)


def _as_float(value, key: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{key} must be a number, got {value!r}")
    return float(value)


def _parse_split(value) -> datetime:
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value).strip().replace("Z", "")
        # YAML may give a date object.
        if hasattr(value, "year") and not isinstance(value, datetime):
            dt = datetime(value.year, value.month, value.day)
        else:
            for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
                try:
                    dt = datetime.strptime(text, fmt)
                    break
                except ValueError:
                    dt = None
            if dt is None:
                raise ConfigError(
                    f"split_date must be YYYY-MM-DD (UTC), got {value!r}"
                )
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt


def validate(cfg: Config) -> None:
    """Raise ConfigError if a field is outside the spec."""
    for key in ("ema_len", "st_period", "atr_len"):
        if getattr(cfg, key) <= 0:
            raise ConfigError(f"{key} must be > 0")
    if cfg.st_factor <= 0:
        raise ConfigError("st_factor must be > 0")
    if cfg.sl_atr <= 0:
        raise ConfigError("sl_atr must be > 0")
    if cfg.rr <= 0:
        raise ConfigError("rr must be > 0")
    if not (0 < cfg.risk_percent <= 5):
        raise ConfigError("risk_percent must be in (0, 5]")
    minimum = max(cfg.ema_len, cfg.atr_len, cfg.st_period) + 1
    if cfg.warmup_bars < minimum:
        raise ConfigError(
            f"warmup_bars must be >= max(ema_len, atr_len, st_period) + 1 "
            f"({minimum}), got {cfg.warmup_bars}"
        )
    if cfg.pip_size <= 0:
        raise ConfigError("pip_size must be > 0")
    if cfg.spread_pips < 0 or cfg.slippage_pips < 0:
        raise ConfigError("spread_pips and slippage_pips must be >= 0")
    if cfg.start_equity <= 0:
        raise ConfigError("start_equity must be > 0")
    if cfg.golden_bars <= 0:
        raise ConfigError("golden_bars must be > 0")
    if not cfg.symbol or not cfg.timeframe:
        raise ConfigError("symbol and timeframe are required")
    if not cfg.data_path:
        raise ConfigError("data_path is required")
    if not cfg.output_dir:
        raise ConfigError("output_dir is required")


def config_from_mapping(raw: dict, config_path: str = "", split_override: str | None = None) -> Config:
    required = [
        "ema_len",
        "st_period",
        "st_factor",
        "atr_len",
        "sl_atr",
        "rr",
        "risk_percent",
        "warmup_bars",
        "allow_long",
        "allow_short",
        "data_path",
        "symbol",
        "timeframe",
        "pip_size",
        "spread_pips",
        "slippage_pips",
        "start_equity",
        "split_date",
        "output_dir",
        "golden_bars",
    ]
    missing = [key for key in required if key not in raw]
    if missing:
        raise ConfigError("config is missing: " + ", ".join(missing))
    split_value = split_override if split_override else raw["split_date"]
    cfg = Config(
        ema_len=_as_int(raw["ema_len"], "ema_len"),
        st_period=_as_int(raw["st_period"], "st_period"),
        st_factor=_as_float(raw["st_factor"], "st_factor"),
        atr_len=_as_int(raw["atr_len"], "atr_len"),
        sl_atr=_as_float(raw["sl_atr"], "sl_atr"),
        rr=_as_float(raw["rr"], "rr"),
        risk_percent=_as_float(raw["risk_percent"], "risk_percent"),
        warmup_bars=_as_int(raw["warmup_bars"], "warmup_bars"),
        allow_long=_as_bool(raw["allow_long"], "allow_long"),
        allow_short=_as_bool(raw["allow_short"], "allow_short"),
        data_path=str(raw["data_path"]),
        symbol=str(raw["symbol"]),
        timeframe=str(raw["timeframe"]),
        pip_size=_as_float(raw["pip_size"], "pip_size"),
        spread_pips=_as_float(raw["spread_pips"], "spread_pips"),
        slippage_pips=_as_float(raw["slippage_pips"], "slippage_pips"),
        start_equity=_as_float(raw["start_equity"], "start_equity"),
        split_date=_parse_split(split_value),
        output_dir=str(raw["output_dir"]),
        golden_bars=_as_int(raw["golden_bars"], "golden_bars"),
        config_path=config_path,
    )
    validate(cfg)
    return cfg


def load_config(path: str | Path, split_override: str | None = None) -> Config:
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"config file not found: {path}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"could not parse {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"{path} must be a mapping of keys")
    return config_from_mapping(raw, config_path=str(path), split_override=split_override)
