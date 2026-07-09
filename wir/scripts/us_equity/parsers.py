"""Source-specific payload parsing.

Every parser fails loudly: NoData for empty payloads, ValueError for malformed
or caliber-violating content. FRED missing markers ('.' or empty) are skipped —
never coerced to 0. Negative yield values are legal (TIPS real rates).
"""
from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

from .time_utils import NY_TZ, US_MARKET_CLOSE_HOUR


FRED_MISSING = ("", ".", "ND", "NA")


class NoData(Exception):
    pass


def parse_fred_csv(text, series):
    """FRED fredgraph.csv → [(date, value_float)], missing markers skipped."""
    reader = csv.reader(io.StringIO(text.strip()))
    rows = list(reader)
    if not rows:
        raise NoData("FRED %s returned an empty document" % series)
    header = rows[0]
    if len(header) < 2 or header[1].strip().upper() != series.upper():
        raise ValueError("FRED response is not for series %s: header=%r" % (series, header))
    observations = []
    seen = set()
    for row in rows[1:]:
        if len(row) < 2:
            raise ValueError("FRED %s row is malformed: %r" % (series, row))
        day, raw = row[0].strip(), row[1].strip()
        if not day:
            raise ValueError("FRED %s row has empty date" % series)
        if day in seen:
            raise ValueError("FRED %s has duplicate date %s" % (series, day))
        seen.add(day)
        if raw in FRED_MISSING:
            continue  # published-missing marker; do NOT write 0
        try:
            observations.append((day, float(raw)))
        except ValueError:
            raise ValueError("FRED %s has non-numeric value %r on %s" % (series, raw, day))
    if not observations:
        raise NoData("FRED %s has no numeric observations" % series)
    observations.sort(key=lambda item: item[0])
    return observations


def parse_cboe_vix_csv(text):
    """Cboe VIX_History.csv (MM/DD/YYYY, OHLC) → [(iso_date, o, h, l, c)]."""
    reader = csv.reader(io.StringIO(text.strip()))
    rows = list(reader)
    if len(rows) <= 1:
        raise NoData("Cboe VIX history is empty")
    header = [cell.strip().upper() for cell in rows[0]]
    if header[:5] != ["DATE", "OPEN", "HIGH", "LOW", "CLOSE"]:
        raise ValueError("Cboe VIX header changed: %r" % rows[0])
    out = []
    seen = set()
    for row in rows[1:]:
        if len(row) < 5:
            raise ValueError("Cboe VIX row malformed: %r" % row)
        try:
            day = datetime.strptime(row[0].strip(), "%m/%d/%Y").date().isoformat()
        except ValueError as exc:
            raise ValueError("Cboe VIX date malformed %r: %s" % (row[0], exc))
        if day in seen:
            raise ValueError("Cboe VIX duplicate date %s" % day)
        seen.add(day)
        try:
            values = [float(cell) for cell in row[1:5]]
        except ValueError:
            raise ValueError("Cboe VIX non-numeric row on %s: %r" % (day, row))
        out.append((day, *values))
    out.sort(key=lambda item: item[0])
    return out


def parse_yahoo_chart(payload, symbol, drop_incomplete_before=None):
    """Yahoo v8 chart JSON → [(ny_date, o, h, l, c, v)].

    Bars stamped after `drop_incomplete_before` (a NY date) are dropped so an
    in-progress NY session never enters the normalized series.
    """
    try:
        result = payload["chart"]["result"][0]
    except (KeyError, IndexError, TypeError):
        error = ((payload or {}).get("chart") or {}).get("error")
        raise NoData("Yahoo chart for %s has no result (error=%s)" % (symbol, error))
    meta = result.get("meta") or {}
    if meta.get("symbol") != symbol:
        raise ValueError("Yahoo returned symbol %r, expected %r" % (meta.get("symbol"), symbol))
    timestamps = result.get("timestamp") or []
    quotes = ((result.get("indicators") or {}).get("quote") or [{}])[0]
    if not timestamps:
        raise NoData("Yahoo chart for %s has no timestamps" % symbol)
    bars = []
    seen = set()
    for i, ts in enumerate(timestamps):
        ny_dt = datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(NY_TZ)
        day = ny_dt.date()
        fields = []
        for key in ("open", "high", "low", "close"):
            values = quotes.get(key) or []
            fields.append(values[i] if i < len(values) else None)
        volumes = quotes.get("volume") or []
        volume = volumes[i] if i < len(volumes) else None
        if any(v is None for v in fields):
            continue  # Yahoo pads holidays with nulls; skip, never fabricate
        if drop_incomplete_before is not None and day > drop_incomplete_before:
            continue
        iso = day.isoformat()
        if iso in seen:
            raise ValueError("Yahoo %s has duplicate NY date %s" % (symbol, iso))
        seen.add(iso)
        bars.append((iso, float(fields[0]), float(fields[1]), float(fields[2]),
                     float(fields[3]), float(volume) if volume is not None else None))
    if not bars:
        raise NoData("Yahoo chart for %s produced no complete bars" % symbol)
    bars.sort(key=lambda item: item[0])
    return bars
