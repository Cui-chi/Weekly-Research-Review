from __future__ import annotations

from . import config
from .http_client import get_json
from .models import MarketAmount
from .parsers import NoTradingData, parse_sse_stock_amount, parse_szse_stock_amount
from .raw_store import save_raw_response
from .time_utils import isoformat_shanghai


ORIGINAL_UNIT = "亿元"


def fetch_sse_amount(observation_date, timeout=20):
    """Fetch SSE stock turnover for a single YYYY-MM-DD date.

    Returns a MarketAmount, or None when the date is a non-trading day.
    """
    fetched_at = isoformat_shanghai()
    params = {
        "sqlId": config.SSE_SQL_ID,
        "PRODUCT_CODE": config.SSE_STOCK_PRODUCT_CODE,
        "type": "inParams",
        "SEARCH_DATE": observation_date,
    }
    headers = {"User-Agent": "Mozilla/5.0", "Referer": config.SSE_REFERER}
    request_url, status, payload = get_json(config.SSE_URL, params, headers=headers, timeout=timeout)
    save_raw_response(
        "sse", config.SSE_SOURCE_NAME, request_url, params, observation_date,
        ORIGINAL_UNIT, fetched_at, status, payload,
    )
    if status != 200:
        raise RuntimeError("sse HTTP status is %s for %s" % (status, observation_date))
    try:
        amount_cny = parse_sse_stock_amount(payload, unit=ORIGINAL_UNIT)
    except NoTradingData:
        return None
    return MarketAmount(
        market="sse",
        date=observation_date,
        amount_cny=amount_cny,
        source=config.SSE_SOURCE_NAME,
        original_unit=ORIGINAL_UNIT,
        fetched_at=fetched_at,
    )


def fetch_szse_amount(observation_date, timeout=20):
    """Fetch SZSE stock turnover for a single YYYY-MM-DD date.

    Returns a MarketAmount, or None when the date is a non-trading day.
    """
    fetched_at = isoformat_shanghai()
    params = {
        "SHOWTYPE": "JSON",
        "CATALOGID": config.SZSE_CATALOG_ID,
        "TABKEY": config.SZSE_TAB_KEY,
        "txtQueryDate": observation_date,
        "random": "0.1",
    }
    headers = {"User-Agent": "Mozilla/5.0", "Referer": config.SZSE_REFERER}
    request_url, status, payload = get_json(config.SZSE_URL, params, headers=headers, timeout=timeout)
    save_raw_response(
        "szse", config.SZSE_SOURCE_NAME, request_url, params, observation_date,
        ORIGINAL_UNIT, fetched_at, status, payload,
    )
    if status != 200:
        raise RuntimeError("szse HTTP status is %s for %s" % (status, observation_date))
    try:
        amount_cny = parse_szse_stock_amount(payload, unit=ORIGINAL_UNIT)
    except NoTradingData:
        return None
    return MarketAmount(
        market="szse",
        date=observation_date,
        amount_cny=amount_cny,
        source=config.SZSE_SOURCE_NAME,
        original_unit=ORIGINAL_UNIT,
        fetched_at=fetched_at,
    )
