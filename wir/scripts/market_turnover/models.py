from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Optional


@dataclass
class MarketAmount:
    """A single market's stock turnover for one trading day, normalized to CNY."""

    market: str            # "sse" or "szse"
    date: str              # YYYY-MM-DD
    amount_cny: float      # stock turnover in CNY (元)
    source: str
    original_unit: str     # e.g. "亿元"
    fetched_at: str


@dataclass
class DailyTurnover:
    """Combined sse + szse stock turnover for one trading day."""

    date: str
    sse_stock_amount_cny: Optional[float]
    szse_stock_amount_cny: Optional[float]
    total_a_share_amount_cny: Optional[float]
    sse_source: str
    szse_source: str
    fetched_at: str
    validation_status: str = "UNVALIDATED"

    def to_dict(self) -> dict:
        return asdict(self)
