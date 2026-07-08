from __future__ import annotations

from datetime import timedelta

from .config import EASTMONEY_PARAMS, EASTMONEY_URL, YAHOO_URL
from .http_client import get_json
from .parsers import parse_eastmoney_klines, parse_yahoo_chart
from .raw_store import save_raw_response
from .time_utils import compact_date, isoformat_shanghai, now_shanghai


def fetch_eastmoney(start_date=None, timeout=15):
    fetched_at = isoformat_shanghai()
    params = dict(EASTMONEY_PARAMS)
    if start_date is None:
        start_date = now_shanghai().date() - timedelta(days=220)
    params["beg"] = compact_date(start_date)
    request_url, status, payload = get_json(EASTMONEY_URL, params, timeout=timeout)
    raw_path, response_hash = save_raw_response("eastmoney", request_url, params, status, fetched_at, payload)
    if status != 200:
        raise RuntimeError("eastmoney HTTP status is %s" % status)
    bars = parse_eastmoney_klines(payload, fetched_at)
    return {
        "source": "eastmoney",
        "request_url": request_url,
        "request_params": params,
        "http_status": status,
        "fetched_at": fetched_at,
        "raw_path": str(raw_path),
        "response_hash": response_hash,
        "bars": bars,
    }


def fetch_yahoo(days=60, timeout=15):
    fetched_at = isoformat_shanghai()
    end_dt = now_shanghai()
    start_dt = end_dt - timedelta(days=days + 5)
    params = {
        "period1": int(start_dt.timestamp()),
        "period2": int((end_dt + timedelta(days=1)).timestamp()),
        "interval": "1d",
        "events": "history",
        "includeAdjustedClose": "true",
    }
    request_url, status, payload = get_json(YAHOO_URL, params, timeout=timeout)
    raw_path, response_hash = save_raw_response("yahoo", request_url, params, status, fetched_at, payload)
    if status != 200:
        raise RuntimeError("yahoo HTTP status is %s" % status)
    bars = parse_yahoo_chart(payload, fetched_at)
    return {
        "source": "yahoo",
        "request_url": request_url,
        "request_params": params,
        "http_status": status,
        "fetched_at": fetched_at,
        "raw_path": str(raw_path),
        "response_hash": response_hash,
        "bars": bars,
    }

