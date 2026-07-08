from __future__ import annotations

from .models import DailyBar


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
    indicators = result.get("indicators") or {}
    quote_list = indicators.get("quote") or []
    if not timestamps or not quote_list:
        raise ValueError("yahoo timestamps or quote is empty")
    quote = quote_list[0]
    opens = quote.get("open") or []
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    closes = quote.get("close") or []
    volumes = quote.get("volume") or []
    from datetime import datetime, timezone, timedelta

    tz = timezone(timedelta(hours=8), name="Asia/Shanghai")
    bars = []
    seen = set()
    for idx, ts in enumerate(timestamps):
        if idx >= min(len(opens), len(highs), len(lows), len(closes), len(volumes)):
            raise ValueError("yahoo quote arrays are shorter than timestamps")
        if closes[idx] is None:
            continue
        date_value = datetime.fromtimestamp(ts, tz).strftime("%Y-%m-%d")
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

