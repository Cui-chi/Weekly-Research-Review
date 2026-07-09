from __future__ import annotations

from . import config


class NoTradingData(Exception):
    """Raised when a source returns a well-formed but empty result for a date
    (i.e. a non-trading day), as distinct from a malformed/invalid payload."""


def yi_to_cny(value_yi: float) -> float:
    return value_yi * config.YI_TO_CNY


def _to_float(value, field_name):
    if value is None:
        raise ValueError("missing numeric field: %s" % field_name)
    text = str(value).strip().replace(",", "")
    if text == "" or text == "-":
        raise ValueError("empty numeric field: %s" % field_name)
    try:
        return float(text)
    except Exception:
        raise ValueError("invalid numeric field %s=%r" % (field_name, value))


def parse_sse_stock_amount(payload, unit="亿元"):
    """Parse the SSE daily stock-turnover payload.

    Returns turnover in CNY for the aggregate stock figure (PRODUCT_CODE 17 =
    主板A + 主板B + 科创板). Raises NoTradingData when the date has no result rows.
    """
    if not isinstance(payload, dict):
        raise ValueError("sse payload is not an object")
    result = payload.get("result")
    if result is None:
        raise ValueError("sse payload has no 'result' field")
    if len(result) == 0:
        raise NoTradingData("sse returned no rows (non-trading day)")
    row = None
    for candidate in result:
        if str(candidate.get("PRODUCT_CODE")).strip() == config.SSE_STOCK_PRODUCT_CODE:
            row = candidate
            break
    if row is None:
        # Refuse to silently fall back to a whole-market or wrong-product figure.
        raise ValueError(
            "sse stock aggregate (PRODUCT_CODE=%s) not found; refusing to substitute another product"
            % config.SSE_STOCK_PRODUCT_CODE
        )
    if "TRADE_AMT" not in row:
        raise ValueError("sse row missing TRADE_AMT (turnover) field")
    if unit != "亿元":
        raise ValueError("unexpected sse unit: %r" % unit)
    amount_yi = _to_float(row.get("TRADE_AMT"), "TRADE_AMT")
    return yi_to_cny(amount_yi)


def _clean_label(value):
    if value is None:
        return ""
    return str(value).replace("&nbsp;", "").strip()


def parse_szse_stock_amount(payload, unit="亿元"):
    """Parse the SZSE '证券类别统计' report.

    Returns turnover in CNY for the top-level '股票' row (主板A + 主板B + 创业板A).
    Funds/ETF/bonds/options are separate top-level rows and are never selected.
    Raises NoTradingData when the report has no rows for the date.
    """
    if not isinstance(payload, list):
        raise ValueError("szse payload is not a list of tabs")
    rows = []
    for tab in payload:
        if isinstance(tab, dict):
            rows.extend(tab.get("data") or [])
    if not rows:
        raise NoTradingData("szse returned no rows (non-trading day)")
    stock_row = None
    for row in rows:
        if _clean_label(row.get("lbmc")) == config.SZSE_STOCK_LABEL:
            stock_row = row
            break
    if stock_row is None:
        raise ValueError(
            "szse top-level '%s' row not found; refusing to substitute a whole-market or other-category figure"
            % config.SZSE_STOCK_LABEL
        )
    if "cjje" not in stock_row:
        raise ValueError("szse stock row missing cjje (turnover) field")
    if unit != "亿元":
        raise ValueError("unexpected szse unit: %r" % unit)
    amount_yi = _to_float(stock_row.get("cjje"), "cjje")
    return yi_to_cny(amount_yi)
