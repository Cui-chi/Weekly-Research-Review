from __future__ import annotations

import json
import tempfile
from pathlib import Path


def index_payload(week_id="2026-W28", weekly_return=-0.01, freshness="FRESH",
                  validation="PASS", partial_week=True, name="沪深300", drop_value=False):
    payload = {
        "indicator": "IDX",
        "name": name,
        "asset_module": "A_SHARE",
        "week_id": week_id,
        "partial_week": partial_week,
        "primary_freshness_status": freshness,
        "historical_validation_status": validation,
    }
    if not drop_value:
        payload["weekly_return"] = weekly_return
    return payload


def turnover_payload(week_id="2026-W28", avg=2839890000000.0, wow=-0.169593, vs20=-0.111817,
                     data_status="FRESH", validation="PRIMARY_ONLY", partial_week=True,
                     name="沪深两市股票成交额", drop_value=False):
    payload = {
        "indicator": "A_SHARE_TURNOVER",
        "name": name,
        "asset_module": "A_SHARE",
        "week_id": week_id,
        "partial_week": partial_week,
        "data_status": data_status,
        "historical_validation_status": validation,
        "wow_change": wow,
        "vs_20d_avg": vs20,
    }
    if not drop_value:
        payload["current_week_avg_amount_cny"] = avg
    return payload


def valuation_payload(indicator="CSI300_VALUATION", week_id="2026-W28", pe_ttm=14.45, pb=1.42,
                      pe_change=-0.0055, pb_change=None, pb_status="NO_HISTORY",
                      data_status="FRESH", validation="PRIMARY_ONLY", partial_week=True,
                      name="沪深300估值", drop_value=False):
    payload = {
        "type": "valuation",
        "indicator": indicator,
        "index_indicator": indicator.replace("_VALUATION", ""),
        "name": name,
        "asset_module": "A_SHARE",
        "week_id": week_id,
        "latest_observation_date": "2026-07-07",
        "pb": pb,
        "previous_week_pe_ttm": 14.53,
        "previous_week_pb": None,
        "pe_weekly_change": pe_change,
        "pb_weekly_change": pb_change,
        "pb_status": pb_status,
        "partial_week": partial_week,
        "data_status": data_status,
        "validation_status": validation,
        "source_authority": "OFFICIAL_INDEX_PROVIDER",
    }
    if not drop_value:
        payload["pe_ttm"] = pe_ttm
    return payload


def build_fixture(indicators, required=None, optional=None):
    """indicators: {indicator: {"type","authority","name","payload" or None}}.

    Writes each present payload to a temp data dir, builds a requirements config,
    and returns (data_dir: Path, requirements_path: Path).
    """
    tmp = Path(tempfile.mkdtemp())
    data_dir = tmp / "data"
    (data_dir / "facts").mkdir(parents=True, exist_ok=True)
    req_indicators = {}
    for indicator, spec in indicators.items():
        rel = "facts/%s.json" % indicator
        if spec.get("payload") is not None:
            (data_dir / rel).write_text(json.dumps(spec["payload"], ensure_ascii=False), encoding="utf-8")
        req_indicators[indicator] = {
            "type": spec["type"],
            "name": spec.get("name", indicator),
            "fact_path": rel,
            "source_authority": spec.get("authority", "UNKNOWN"),
        }
    requirements = {"A_SHARE": {
        "required_indicators": required or list(indicators.keys()),
        "optional_indicators": optional or [],
        "indicators": req_indicators,
    }}
    req_path = tmp / "module_requirements.json"
    req_path.write_text(json.dumps(requirements, ensure_ascii=False), encoding="utf-8")
    return data_dir, req_path


def current_five(**kwargs):
    """The five real A-share indicators (indices + turnover + valuations)."""
    indicators = current_three(**{k: v for k, v in kwargs.items()
                                  if k in ("csi300_validation", "a500_validation", "turnover_validation")})
    indicators["CSI300_VALUATION"] = {
        "type": "valuation", "authority": "OFFICIAL_INDEX_PROVIDER", "name": "沪深300估值",
        "payload": valuation_payload(**kwargs.get("CSI300_VALUATION", {})),
    }
    indicators["CSI_A500_VALUATION"] = {
        "type": "valuation", "authority": "OFFICIAL_INDEX_PROVIDER", "name": "中证A500估值",
        "payload": valuation_payload(indicator="CSI_A500_VALUATION", name="中证A500估值",
                                     pe_ttm=16.67, pb=None, pb_status="NOT_AVAILABLE",
                                     **kwargs.get("CSI_A500_VALUATION", {})),
    }
    return indicators


def current_three(csi300_validation="PASS_WITH_STALE_BACKUP", a500_validation="PRIMARY_ONLY",
                  turnover_validation="PRIMARY_ONLY", **overrides):
    """The three real A-share indicators with configurable validation states."""
    return {
        "CSI300": {"type": "index_return", "authority": "NON_OFFICIAL_MARKET_SOURCE", "name": "沪深300",
                   "payload": index_payload(validation=csi300_validation, name="沪深300",
                                            **overrides.get("CSI300", {}))},
        "CSI_A500": {"type": "index_return", "authority": "NON_OFFICIAL_MARKET_SOURCE", "name": "中证A500",
                     "payload": index_payload(validation=a500_validation, name="中证A500",
                                              **overrides.get("CSI_A500", {}))},
        "A_SHARE_TURNOVER": {"type": "market_turnover", "authority": "OFFICIAL_EXCHANGE",
                             "name": "沪深两市股票成交额",
                             "payload": turnover_payload(validation=turnover_validation,
                                                         **overrides.get("A_SHARE_TURNOVER", {}))},
    }
