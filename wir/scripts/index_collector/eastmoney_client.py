from __future__ import annotations

from datetime import timedelta

from .config import EASTMONEY_BASE_PARAMS, EASTMONEY_URL
from .http_client import get_json
from .models import DailyBar
from .raw_store import save_raw_response
from .time_utils import compact_date, isoformat_shanghai, now_shanghai


def _to_float(value, field_name):
    if value is None or value == "":
        raise ValueError("empty numeric field: %s" % field_name)
    try:
        return float(value)
    except Exception:
        raise ValueError("invalid numeric field %s=%r" % (field_name, value))


def parse_eastmoney_klines(payload, fetched_at):
    data = payload.get("data")
    if not data:
        raise ValueError("eastmoney data is empty")
    klines = data.get("klines")
    if not klines:
        raise ValueError("eastmoney klines is empty")
    bars = []
    seen = set()
    for item in klines:
        parts = item.split(",")
        if len(parts) < 7:
            raise ValueError("eastmoney kline field count is insufficient: %r" % item)
        date_value = parts[0]
        if date_value in seen:
            raise ValueError("duplicate date in eastmoney response: %s" % date_value)
        seen.add(date_value)
        bars.append(
            DailyBar(
                date=date_value,
                open=_to_float(parts[1], "open"),
                close=_to_float(parts[2], "close"),
                high=_to_float(parts[3], "high"),
                low=_to_float(parts[4], "low"),
                volume=_to_float(parts[5], "volume"),
                amount=_to_float(parts[6], "amount"),
                source="eastmoney",
                fetched_at=fetched_at,
            )
        )
    return bars


def fetch_eastmoney(config, start_date=None, timeout=15):
    fetched_at = isoformat_shanghai()
    params = dict(EASTMONEY_BASE_PARAMS)
    params["secid"] = config.eastmoney_secid
    if start_date is None:
        start_date = now_shanghai().date() - timedelta(days=220)
    params["beg"] = compact_date(start_date)
    request_url, status, payload = get_json(EASTMONEY_URL, params, timeout=timeout)
    raw_path, response_hash = save_raw_response(
        config.indicator, "eastmoney", request_url, params, status, fetched_at, payload
    )
    if status != 200:
        raise RuntimeError("eastmoney HTTP status is %s" % status)
    bars = parse_eastmoney_klines(payload, fetched_at)
    meta = payload.get("data") or {}
    return {
        "source": "eastmoney",
        "request_url": request_url,
        "request_params": params,
        "http_status": status,
        "fetched_at": fetched_at,
        "raw_path": str(raw_path),
        "response_hash": response_hash,
        "remote_name": meta.get("name"),
        "remote_code": meta.get("code"),
        "remote_market": meta.get("market"),
        "bars": bars,
    }

