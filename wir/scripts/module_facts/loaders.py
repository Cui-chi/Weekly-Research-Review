from __future__ import annotations

import json

from . import config
from .models import IndicatorFact


def load_indicator_fact(indicator, indicator_cfg, data_dir=config.DATA_DIR):
    """Load a single-indicator fact file into the common IndicatorFact form.

    This is strictly read-only: it never re-fetches, never recomputes market
    data, and never writes back to the single-indicator file.
    """
    fact_type = indicator_cfg["type"]
    name = indicator_cfg.get("name", indicator)
    authority = indicator_cfg.get("source_authority", "UNKNOWN")
    mapping = config.TYPE_FIELDS.get(fact_type)
    if mapping is None:
        raise ValueError("unknown fact type %r for indicator %s" % (fact_type, indicator))

    path = data_dir / indicator_cfg["fact_path"]
    fact = IndicatorFact(indicator=indicator, type=fact_type, name=name, source_authority=authority)
    if not path.exists():
        fact.load_error = "fact file not found: %s" % path
        return fact

    fact.exists = True
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        fact.load_error = "failed to parse fact file: %s" % exc
        return fact

    fact.week_id = payload.get("week_id")
    fact.partial_week = payload.get("partial_week")
    fact.data_status = payload.get(mapping["data_status_field"])
    fact.validation_status = payload.get(mapping["validation_field"])
    if payload.get("source_authority"):
        fact.source_authority = payload["source_authority"]
    if "name" in payload:
        fact.name = payload.get("name") or name

    value_field = mapping["value_field"]
    fact.core_present = value_field in payload
    fact.value = payload.get(value_field)
    fact.output_values = {k: payload.get(k) for k in mapping["output_value_fields"]}
    return fact


def load_all(module, requirements, data_dir=config.DATA_DIR):
    required = requirements["required_indicators"]
    optional = requirements.get("optional_indicators", [])
    indicators_cfg = requirements["indicators"]
    facts = {}
    for indicator in list(required) + list(optional):
        if indicator not in indicators_cfg:
            raise KeyError("indicator %s has no config entry" % indicator)
        facts[indicator] = load_indicator_fact(indicator, indicators_cfg[indicator], data_dir=data_dir)
    return facts
