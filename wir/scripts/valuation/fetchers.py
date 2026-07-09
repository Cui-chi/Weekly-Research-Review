from __future__ import annotations

from datetime import timedelta

from . import config
from .http_client import get_json
from .parsers import NoData, parse_index_perf_pe, parse_valuation_snapshot_pb
from .raw_store import save_raw_response
from .time_utils import compact_date, isoformat_shanghai, now_shanghai


def _headers():
    return {"User-Agent": "Mozilla/5.0", "Referer": config.CSINDEX_REFERER}


def fetch_pe_series(indicator, start_date=None, end_date=None, timeout=25):
    """Fetch the official PE-TTM daily series for one index.

    Returns {"observations": [(date, pe_ttm), ...], ...meta}. Empty ranges raise
    NoData upstream and are surfaced (never silently swallowed).
    """
    index_cfg = config.INDEXES[indicator]
    fetched_at = isoformat_shanghai()
    today = now_shanghai().date()
    if end_date is None:
        end_date = today
    if start_date is None:
        start_date = today - timedelta(days=config.FETCH_WINDOW_DAYS)
    params = {
        "indexCode": index_cfg["index_code"],
        "startDate": compact_date(start_date),
        "endDate": compact_date(end_date),
    }
    request_url, status, payload = get_json(config.CSINDEX_PERF_URL, params, headers=_headers(), timeout=timeout)
    observations = None
    error = None
    try:
        observations = parse_index_perf_pe(payload, index_cfg["index_code"])
    except NoData as exc:
        error = exc
    latest = observations[-1][0] if observations else None
    save_raw_response("csindex_perf", indicator, index_cfg["index_code"], request_url, params,
                      latest, fetched_at, status, payload)
    if status != 200:
        raise RuntimeError("csindex perf HTTP status is %s for %s" % (status, indicator))
    if error is not None:
        raise error
    return {
        "indicator": indicator,
        "source": config.SOURCE_NAME,
        "request_url": request_url,
        "fetched_at": fetched_at,
        "observations": observations,
    }


def fetch_pb_snapshot(indicator, timeout=25):
    """Fetch the official valuation snapshot and extract this index's PB.

    Returns (date, pb) or None when the snapshot does not cover the index
    (中证A500 is not covered; that is an explicit 'not connected', never a 0).
    """
    index_cfg = config.INDEXES[indicator]
    fetched_at = isoformat_shanghai()
    params = {"indexCode": index_cfg["index_code"]}
    request_url, status, payload = get_json(config.CSINDEX_VALUATION_URL, params, headers=_headers(), timeout=timeout)
    result = None
    error = None
    try:
        result = parse_valuation_snapshot_pb(payload, index_cfg["snapshot_name"])
    except NoData as exc:
        error = exc
    save_raw_response("csindex_valuation", indicator, index_cfg["index_code"], request_url, params,
                      result[0] if result else None, fetched_at, status, payload)
    if status != 200:
        raise RuntimeError("csindex valuation HTTP status is %s" % status)
    if error is not None:
        raise error
    return result
