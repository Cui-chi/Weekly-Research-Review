"""Weekly fact generation for US-equity indicators.

Weeks are ISO weeks over New York trading dates. Weekly changes always compare
against the previous ISO week's last available observation; when that is
missing the change stays null with an explicit reason — never substituted.

Yield weekly changes are expressed in percentage points and basis points
(2.10% -> 2.25% is +0.15pp / +15bp), never as a relative percent headline.
"""
from __future__ import annotations

import json
import os

from . import config
from .time_utils import (
    friday_of_week,
    isoformat_shanghai,
    now_ny,
    parse_date,
    week_id_of,
)


def _write_fact(indicator, payload):
    path = config.weekly_fact_path(indicator)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    json.loads(text)
    tmp = path.with_name(path.name + ".tmp.%s" % os.getpid())
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
    return path


def _split_weeks(records):
    """(week_id, latest_record, previous_week_last_record | None)."""
    if not records:
        raise ValueError("no records to build a weekly fact from")
    latest = records[-1]
    week_id = week_id_of(parse_date(latest.date))
    previous = None
    for record in reversed(records):
        if week_id_of(parse_date(record.date)) < week_id:
            previous = record
            break
    return week_id, latest, previous


def _partial_week(week_id, reference=None):
    ref = (reference or now_ny()).date()
    return ref <= friday_of_week(week_id)


def generate_index_fact(indicator, bars, freshness, cross_status, cross_source="fred",
                        reference=None):
    cfg = config.indicator_config(indicator)
    week_id, latest, previous = _split_weeks(bars)
    weekly_return = None
    if previous is not None and previous.close:
        weekly_return = latest.close / previous.close - 1
    payload = {
        "type": "index_return",
        "indicator": indicator,
        "name": cfg["name"],
        "asset_module": config.MODULE,
        "week_id": week_id,
        "current_week_last_trade_date": latest.date,
        "current_week_close": latest.close,
        "previous_week_last_trade_date": previous.date if previous else None,
        "previous_week_close": previous.close if previous else None,
        "weekly_return": weekly_return,
        "partial_week": _partial_week(week_id, reference),
        "primary_source": latest.source,
        "primary_freshness_status": freshness["freshness_status"],
        "historical_validation_source": cross_source,
        "historical_validation_status": cross_status,
        "source_authority": cfg["source_authority"],
        "generated_at": isoformat_shanghai(),
    }
    if weekly_return is None:
        payload["weekly_return_unavailable_reason"] = "previous week has no observations"
    return payload


def generate_yield_fact(indicator, observations, freshness, reference=None):
    cfg = config.indicator_config(indicator)
    week_id, latest, previous = _split_weeks(observations)
    change_pp = None
    change_bp = None
    if previous is not None:
        change_pp = round(latest.value - previous.value, 6)
        change_bp = round(change_pp * 100, 4)
    payload = {
        "type": "yield",
        "indicator": indicator,
        "name": cfg["name"],
        "asset_module": config.MODULE,
        "week_id": week_id,
        "latest_observation_date": latest.date,
        "latest_value_percent": latest.value,
        "previous_week_observation_date": previous.date if previous else None,
        "previous_week_value_percent": previous.value if previous else None,
        "weekly_change_percentage_points": change_pp,
        "weekly_change_basis_points": change_bp,
        "partial_week": _partial_week(week_id, reference),
        "primary_source": latest.source,
        "data_status": freshness["freshness_status"],
        "validation_status": "PRIMARY_ONLY",
        "source_authority": cfg["source_authority"],
        "generated_at": isoformat_shanghai(),
    }
    if previous is None:
        payload["weekly_change_unavailable_reason"] = "previous week has no observations"
    return payload


def generate_market_indicator_fact(indicator, observations, freshness, reference=None):
    cfg = config.indicator_config(indicator)
    week_id, latest, previous = _split_weeks(observations)
    weekly_change = None
    weekly_return = None
    if previous is not None:
        weekly_change = round(latest.value - previous.value, 6)
        if previous.value:
            weekly_return = latest.value / previous.value - 1
    payload = {
        "type": "market_indicator",
        "indicator": indicator,
        "name": cfg["name"],
        "caliber": cfg.get("caliber"),
        "caliber_note": cfg.get("caliber_note"),
        "asset_module": config.MODULE,
        "week_id": week_id,
        "latest_observation_date": latest.date,
        "latest_value": latest.value,
        "previous_week_observation_date": previous.date if previous else None,
        "previous_week_value": previous.value if previous else None,
        "weekly_change": weekly_change,
        "weekly_return": weekly_return,
        "partial_week": _partial_week(week_id, reference),
        "primary_source": latest.source,
        "data_status": freshness["freshness_status"],
        "validation_status": "PRIMARY_ONLY",
        "source_authority": cfg["source_authority"],
        "generated_at": isoformat_shanghai(),
    }
    if previous is None:
        payload["weekly_change_unavailable_reason"] = "previous week has no observations"
    return payload


def write_fact(indicator, payload):
    return _write_fact(indicator, payload)
