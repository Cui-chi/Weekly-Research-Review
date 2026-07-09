from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Optional


@dataclass
class ValuationBar:
    """One index's valuation observation for one trading day.

    pe_ttm is 滚动市盈率 (PE TTM) from the official CSI index-perf series.
    pb is 市净率 from the official CSI valuation snapshot; None when the source
    does not cover the index (never substituted, never written as 0).
    """

    date: str                    # YYYY-MM-DD
    pe_ttm: Optional[float]
    pb: Optional[float]
    source: str
    source_authority: str
    fetched_at: str
    validation_status: str = "UNVALIDATED"

    def to_dict(self) -> dict:
        return asdict(self)
