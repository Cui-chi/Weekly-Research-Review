from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class PriceBar:
    """One daily OHLC(V) bar for an index-type indicator."""
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: float | None
    source: str
    source_authority: str
    fetched_at: str
    validation_status: str = "PENDING"


@dataclass
class Observation:
    """One daily value observation (yield / dollar index / VIX close)."""
    date: str
    value: float
    source: str
    source_authority: str
    fetched_at: str
    validation_status: str = "PENDING"
