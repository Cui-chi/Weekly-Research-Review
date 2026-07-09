from __future__ import annotations

from wir.scripts.market_turnover.models import DailyTurnover


def make_record(date, sse=None, szse=None, total="auto", status="PASS", fetched_at="2026-07-08T09:00:00+08:00"):
    if total == "auto":
        total = (sse + szse) if (sse is not None and szse is not None) else None
    return DailyTurnover(
        date=date,
        sse_stock_amount_cny=sse,
        szse_stock_amount_cny=szse,
        total_a_share_amount_cny=total,
        sse_source="sse_official" if sse is not None else "",
        szse_source="szse_official" if szse is not None else "",
        fetched_at=fetched_at,
        validation_status=status,
    )


YI = 100000000
