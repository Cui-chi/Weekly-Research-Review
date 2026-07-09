"""Remote fetchers: one function per (indicator, source-kind).

Each fetch saves the untouched raw payload with provenance BEFORE parsing, so a
parse failure still leaves an auditable raw record. Returned objects are
normalized models stamped with source + authority + fetch time.
"""
from __future__ import annotations

from datetime import timedelta

from . import config
from .http_client import CURL_COMPAT_USER_AGENT, get_json, get_text
from .models import Observation, PriceBar
from .parsers import parse_cboe_vix_csv, parse_fred_csv, parse_yahoo_chart
from .raw_store import save_raw
from .time_utils import isoformat_shanghai, last_complete_ny_trading_date, now_ny


def fetch_fred_series(indicator, series, history_days=None):
    start = (now_ny().date() - timedelta(days=history_days or config.HISTORY_DAYS)).isoformat()
    params = {"id": series, "cosd": start}
    request_url, status, body = get_text(config.FRED_CSV_URL, params, timeout=config.REQUEST_TIMEOUT,
                                         user_agent=CURL_COMPAT_USER_AGENT)
    save_raw(indicator, "fred", request_url, params, status, body)
    observations = parse_fred_csv(body, series)
    cfg = config.indicator_config(indicator)
    fetched_at = isoformat_shanghai()
    return [Observation(date=day, value=value, source="fred:%s" % series,
                        source_authority=cfg["source_authority"], fetched_at=fetched_at)
            for day, value in observations]


def fetch_yahoo_index(indicator):
    cfg = config.indicator_config(indicator)
    symbol = cfg["primary"]["symbol"]
    params = {"range": "6mo", "interval": "1d"}
    request_url, status, payload = get_json(
        config.YAHOO_CHART_URL.format(symbol=symbol.replace("^", "%5E")),
        params, timeout=config.REQUEST_TIMEOUT)
    save_raw(indicator, "yahoo", request_url, params, status, payload)
    cutoff = last_complete_ny_trading_date()
    bars = parse_yahoo_chart(payload, symbol, drop_incomplete_before=cutoff)
    fetched_at = isoformat_shanghai()
    return [PriceBar(date=day, open=o, high=h, low=l, close=c, volume=v,
                     source="yahoo:%s" % symbol, source_authority=cfg["source_authority"],
                     fetched_at=fetched_at)
            for day, o, h, l, c, v in bars]


def fetch_fred_backup_closes(indicator):
    """Official-channel FRED closes for cross-validating a Yahoo index series."""
    cfg = config.indicator_config(indicator)
    series = cfg["backup"]["series"]
    start = (now_ny().date() - timedelta(days=config.HISTORY_DAYS)).isoformat()
    params = {"id": series, "cosd": start}
    request_url, status, body = get_text(config.FRED_CSV_URL, params, timeout=config.REQUEST_TIMEOUT,
                                         user_agent=CURL_COMPAT_USER_AGENT)
    save_raw(indicator, "fred_backup", request_url, params, status, body)
    observations = parse_fred_csv(body, series)
    return dict(observations)


def fetch_cboe_vix(indicator="VIX"):
    request_url, status, body = get_text(config.CBOE_VIX_URL, timeout=config.REQUEST_TIMEOUT)
    save_raw(indicator, "cboe", request_url, {}, status, body)
    rows = parse_cboe_vix_csv(body)
    cutoff = last_complete_ny_trading_date().isoformat()
    rows = [row for row in rows if row[0] <= cutoff]
    if not rows:
        raise ValueError("Cboe VIX has no complete NY trading day rows")
    cfg = config.indicator_config(indicator)
    fetched_at = isoformat_shanghai()
    return [Observation(date=day, value=close, source="cboe:VIX",
                        source_authority=cfg["source_authority"], fetched_at=fetched_at)
            for day, _o, _h, _l, close in rows]
