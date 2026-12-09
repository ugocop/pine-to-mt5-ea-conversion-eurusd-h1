"""Load and validate the OHLC CSV. No synthetic bars are created here."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

REQUIRED_COLUMNS = ["time", "open", "high", "low", "close", "tick_volume"]


class DataError(Exception):
    """The CSV is missing or does not match the expected columns."""


@dataclass
class Bars:
    time: list[datetime]
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    tick_volume: np.ndarray
    duplicates_dropped: int
    weekday_gaps: int
    path: str

    def __len__(self) -> int:
        return len(self.time)

    def slice_to(self, end: int) -> "Bars":
        """Return bars[0:end]. Used by the no-lookahead check."""
        return Bars(
            time=list(self.time[:end]),
            open=self.open[:end].copy(),
            high=self.high[:end].copy(),
            low=self.low[:end].copy(),
            close=self.close[:end].copy(),
            tick_volume=self.tick_volume[:end].copy(),
            duplicates_dropped=self.duplicates_dropped,
            weekday_gaps=self.weekday_gaps,
            path=self.path,
        )


def bar_duration(times: list[datetime]) -> timedelta:
    """Smallest positive gap between opens. On this H1 file that is one hour."""
    best: timedelta | None = None
    for prev, nxt in zip(times, times[1:]):
        delta = nxt - prev
        if delta.total_seconds() <= 0:
            continue
        if best is None or delta < best:
            best = delta
    if best is None:
        raise DataError("cannot infer bar duration from fewer than 2 increasing timestamps")
    return best


def weekday_gap_count(times: list[datetime]) -> int:
    """Count gaps longer than 3 hours whose endpoints are weekdays and that do not cross a weekend.

    Friday-to-Sunday and Friday-to-Monday gaps are weekend gaps and are not counted.
    Gaps are logged by the caller; they are not filled.
    """
    count = 0
    three_hours = timedelta(hours=3)
    for prev, nxt in zip(times, times[1:]):
        delta = nxt - prev
        if delta <= three_hours:
            continue
        if prev.weekday() >= 5 or nxt.weekday() >= 5:
            continue
        weekend = False
        day = (prev + timedelta(days=1)).date()
        end = nxt.date()
        while day <= end:
            if day.weekday() >= 5:
                weekend = True
                break
            day = day + timedelta(days=1)
        if weekend:
            continue
        count += 1
    return count


def load_bars(path: str | Path) -> Bars:
    path = Path(path)
    if not path.is_file():
        raise DataError(
            f"price file not found: {path}. Expected columns: {', '.join(REQUIRED_COLUMNS)}"
        )
    try:
        frame = pd.read_csv(path)
    except Exception as exc:
        raise DataError(f"could not read {path}: {exc}") from exc

    missing = [name for name in REQUIRED_COLUMNS if name not in frame.columns]
    if missing:
        raise DataError(
            f"{path} is missing columns: {', '.join(missing)}. "
            f"Required names: {', '.join(REQUIRED_COLUMNS)}"
        )

    try:
        times = pd.to_datetime(frame["time"], format="%Y-%m-%d %H:%M:%S", utc=True)
    except Exception as exc:
        raise DataError(
            f"{path} column 'time' must be UTC timestamps YYYY-MM-DD HH:MM:SS ({exc})"
        ) from exc
    frame = frame.copy()
    frame["time"] = times

    duplicates = int(frame["time"].duplicated().sum())
    if duplicates:
        frame = frame.loc[~frame["time"].duplicated(keep="first")].copy()
    frame = frame.sort_values("time", kind="mergesort").reset_index(drop=True)

    for name in ("open", "high", "low", "close", "tick_volume"):
        frame[name] = pd.to_numeric(frame[name], errors="coerce")
        if frame[name].isna().any():
            bad = frame.loc[frame[name].isna(), "time"].iloc[0]
            raise DataError(f"{path} has a non-numeric {name} at {bad}")

    bad_hl = frame["high"] < frame["low"]
    if bool(bad_hl.any()):
        first = frame.loc[bad_hl, "time"].iloc[0]
        raise DataError(
            f"rejected {int(bad_hl.sum())} rows with high < low; first at {first}"
        )

    py_times = [ts.to_pydatetime() for ts in frame["time"]]
    gaps = weekday_gap_count(py_times)
    print(f"Duplicate timestamps dropped: {duplicates}")
    print(f"Weekday gaps longer than 3 hours: {gaps}")

    return Bars(
        time=py_times,
        open=frame["open"].to_numpy(dtype=np.float64),
        high=frame["high"].to_numpy(dtype=np.float64),
        low=frame["low"].to_numpy(dtype=np.float64),
        close=frame["close"].to_numpy(dtype=np.float64),
        tick_volume=frame["tick_volume"].to_numpy(dtype=np.float64),
        duplicates_dropped=duplicates,
        weekday_gaps=gaps,
        path=str(path),
    )
