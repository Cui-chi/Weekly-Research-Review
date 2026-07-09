from __future__ import annotations

from . import config
from .time_utils import SHANGHAI_TZ, from_compact
from datetime import datetime


class NoData(Exception):
    """Well-formed but empty result (e.g. a date range with no trading days)."""


def _to_float(value, field_name):
    if value is None or (isinstance(value, str) and value.strip() in ("", "-")):
        raise ValueError("empty numeric field: %s" % field_name)
    try:
        return float(value)
    except Exception:
        raise ValueError("invalid numeric field %s=%r" % (field_name, value))


def parse_index_perf_pe(payload, expected_index_code):
    """Parse the CSI index-perf series into [(date, pe_ttm), ...].

    Only the confirmed-TTM `peg` field is read; rows lacking it are rejected
    rather than silently substituting the static `pe` caliber.
    """
    if not isinstance(payload, dict):
        raise ValueError("csindex perf payload is not an object")
    if str(payload.get("code")) not in ("200", "0"):
        raise ValueError("csindex perf returned code=%r msg=%r" % (payload.get("code"), payload.get("msg")))
    rows = payload.get("data")
    if rows is None:
        raise ValueError("csindex perf payload has no 'data' field")
    if not rows:
        raise NoData("csindex perf returned no rows")
    result = []
    seen = set()
    for row in rows:
        code = str(row.get("indexCode") or "")
        if code != expected_index_code:
            raise ValueError("csindex perf row indexCode=%r, expected %s" % (row.get("indexCode"), expected_index_code))
        raw_date = str(row.get("tradeDate") or "")
        if len(raw_date) != 8:
            raise ValueError("csindex perf row has invalid tradeDate: %r" % row.get("tradeDate"))
        raw_pe = row.get(config.PE_SOURCE_FIELD)
        today_compact = datetime.now(SHANGHAI_TZ).strftime("%Y%m%d")
        if raw_date >= today_compact and (raw_pe is None or (isinstance(raw_pe, str) and raw_pe.strip() in ("", "-"))):
            continue
        date_value = from_compact(raw_date)
        if date_value in seen:
            raise ValueError("duplicate date in csindex perf response: %s" % date_value)
        seen.add(date_value)
        pe_ttm = _to_float(raw_pe, config.PE_SOURCE_FIELD)
        result.append((date_value, pe_ttm))
    if not result:
        raise NoData("csindex perf returned no usable PE rows")
    return result


def parse_valuation_snapshot_pb(payload, snapshot_name):
    """Parse the CSI indexValuation snapshot; returns (date, pb) for one index.

    Returns None when the index is not covered by the snapshot (e.g. 中证A500),
    which is 'not connected', never a zero.
    """
    if not isinstance(payload, dict):
        raise ValueError("csindex valuation payload is not an object")
    if str(payload.get("code")) not in ("200", "0"):
        raise ValueError("csindex valuation returned code=%r" % payload.get("code"))
    data = payload.get("data") or {}
    raw_date = str(data.get("tradeDate") or "")
    rows = data.get("indexValuations") or []
    if not rows:
        raise NoData("csindex valuation snapshot is empty")
    if len(raw_date) != 8:
        raise ValueError("csindex valuation has invalid tradeDate: %r" % data.get("tradeDate"))
    if snapshot_name is None:
        return None
    for row in rows:
        if (row.get("indexName") or "").strip() == snapshot_name:
            pb = _to_float(row.get("pb"), "pb")
            return from_compact(raw_date), pb
    return None
