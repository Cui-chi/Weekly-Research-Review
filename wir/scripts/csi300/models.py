from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Optional


@dataclass
class DailyBar:
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    amount: Optional[float]
    source: str
    fetched_at: str
    validation_status: str = "UNVALIDATED"

    def to_dict(self) -> dict:
        return asdict(self)
