from __future__ import annotations

from . import config
from .models import DailyTurnover
from .time_utils import isoformat_shanghai


def combine_daily(sse_amounts, szse_amounts, fetched_at=None):
    """Combine per-market MarketAmount lists into DailyTurnover records keyed by date.

    A record's total is only populated when BOTH markets are present for the date;
    if either market is missing the total is left None and the record is marked so
    downstream validation can flag it.
    """
    fetched_at = fetched_at or isoformat_shanghai()
    sse_by_date = {a.date: a for a in sse_amounts if a is not None}
    szse_by_date = {a.date: a for a in szse_amounts if a is not None}
    all_dates = sorted(set(sse_by_date) | set(szse_by_date))
    records = []
    for d in all_dates:
        sse = sse_by_date.get(d)
        szse = szse_by_date.get(d)
        sse_amount = sse.amount_cny if sse else None
        szse_amount = szse.amount_cny if szse else None
        if sse_amount is not None and szse_amount is not None:
            total = sse_amount + szse_amount
        else:
            total = None
        records.append(
            DailyTurnover(
                date=d,
                sse_stock_amount_cny=sse_amount,
                szse_stock_amount_cny=szse_amount,
                total_a_share_amount_cny=total,
                sse_source=sse.source if sse else "",
                szse_source=szse.source if szse else "",
                fetched_at=fetched_at,
            )
        )
    return records
