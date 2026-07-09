from __future__ import annotations

from datetime import datetime, timedelta

from .config import YAHOO_URL_TEMPLATE
from .http_client import get_json
from .models import DailyBar
from .raw_store import save_raw_response
from .time_utils import SHANGHAI_TZ, isoformat_shanghai, now_shanghai


def _to_float(value, field_name):
    if value is None or value == "":
        raise ValueError("empty numeric field: %s" % field_name)
    try:
        return float(value)
    except Exception:
        raise ValueError("invalid numeric field %s=%r" % (field_name, value))


def parse_yahoo_chart(payload, fetched_at):
    chart = payload.get("chart") or {}
    error = chart.get("error")
    if error:
        raise ValueError("yahoo chart error: %s" % error)
    results = chart.get("result") or []
    if not results:
        raise ValueError("yahoo result is empty")
    result = results[0]
    timestamps = result.get("timestamp") or []
    quote_list = (result.get("indicators") or {}).get("quote") or []
    if not timestamps or not quote_list:
        raise ValueError("yahoo timestamps or quote is empty")
    quote = quote_list[0]
    opens = quote.get("open") or []
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    closes = quote.get("close") or []
    volumes = quote.get("volume") or []
    bars = []
    seen = set()
    for idx, ts in enumerate(timestamps):
        if idx >= min(len(opens), len(highs), len(lows), len(closes), len(volumes)):
            raise ValueError("yahoo quote arrays are shorter than timestamps")
        if closes[idx] is None:
            continue
        date_value = datetime.fromtimestamp(ts, SHANGHAI_TZ).strftime("%Y-%m-%d")
        if date_value in seen:
            raise ValueError("duplicate date in yahoo response: %s" % date_value)
        seen.add(date_value)
        bars.append(
            DailyBar(
                date=date_value,
                open=_to_float(opens[idx], "open"),
                high=_to_float(highs[idx], "high"),
                low=_to_float(lows[idx], "low"),
                close=_to_float(closes[idx], "close"),
                volume=_to_float(volumes[idx], "volume"),
                amount=None,
                source="yahoo",
                fetched_at=fetched_at,
            )
        )
    if not bars:
        raise ValueError("yahoo produced no usable daily bars")
    return bars


def fetch_yahoo(config, days=60, timeout=15):
    if not config.yahoo_symbol:
        raise ValueError("yahoo symbol is not configured for %s" % config.indicator)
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
    url = YAHOO_URL_TEMPLATE.format(symbol=config.yahoo_symbol)
    request_url, status, payload = get_json(url, params, timeout=timeout)
    raw_path, response_hash = save_raw_response(config.indicator, "yahoo", request_url, params, status, fetched_at, payload)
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

