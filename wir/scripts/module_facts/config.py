from __future__ import annotations

import json
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[3]
DATA_DIR = ROOT_DIR / "wir" / "data"
CONFIG_PATH = ROOT_DIR / "wir" / "config" / "module_requirements.json"

MODULE_FACTS_DIR = DATA_DIR / "facts" / "modules"
VALIDATION_MODULE_DIR = DATA_DIR / "validation" / "modules"

BUILDER_VERSION = "1.0"

# Per fact-type mapping from the single-indicator fact schema onto the common
# internal representation. Keeps the builder agnostic to indicator specifics.
TYPE_FIELDS = {
    "index_return": {
        "value_field": "weekly_return",
        "data_status_field": "primary_freshness_status",
        "validation_field": "historical_validation_status",
        "output_value_fields": ["weekly_return", "current_week_last_trade_date"],
    },
    "market_turnover": {
        "value_field": "current_week_avg_amount_cny",
        "data_status_field": "data_status",
        "validation_field": "historical_validation_status",
        "output_value_fields": [
            "current_week_avg_amount_cny", "previous_week_avg_amount_cny",
            "wow_change", "rolling_20d_avg_amount_cny", "vs_20d_avg",
            "current_week_trade_days", "latest_trade_date",
        ],
    },
    "valuation": {
        "value_field": "pe_ttm",
        "data_status_field": "data_status",
        "validation_field": "validation_status",
        "output_value_fields": [
            "pe_ttm", "pb", "previous_week_pe_ttm", "previous_week_pb",
            "pe_weekly_change", "pb_weekly_change", "pb_status",
            "latest_observation_date", "index_indicator",
        ],
    },
    "yield": {
        "value_field": "latest_value_percent",
        "data_status_field": "data_status",
        "validation_field": "validation_status",
        "output_value_fields": [
            "latest_value_percent", "previous_week_value_percent",
            "previous_week_observation_date", "weekly_change_percentage_points",
            "weekly_change_basis_points", "latest_observation_date",
        ],
    },
    "market_indicator": {
        "value_field": "latest_value",
        "data_status_field": "data_status",
        "validation_field": "validation_status",
        "output_value_fields": [
            "latest_value", "previous_week_value", "previous_week_observation_date",
            "weekly_change", "weekly_return", "latest_observation_date",
            "caliber", "caliber_note",
        ],
    },
}


def load_requirements(module, path=CONFIG_PATH):
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if module not in payload:
        raise KeyError("no module requirements configured for %s" % module)
    return payload[module]


def module_fact_path(module):
    return MODULE_FACTS_DIR / ("%s_weekly.json" % module.lower())


def implementation_report_path(module):
    return VALIDATION_MODULE_DIR / ("%s_module_builder_implementation_report.md" % module.lower())
