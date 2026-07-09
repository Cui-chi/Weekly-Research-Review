from __future__ import annotations

import json

from wir.scripts.module_facts import config as mf_config


def load_module_fact(module="A_SHARE"):
    path = mf_config.module_fact_path(module)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _base_result(module, archive_file):
    from .models import empty_data_result

    result = empty_data_result(module)
    result["archive_created"] = bool(archive_file)
    result["archive_file"] = str(archive_file) if archive_file else None
    return result


def extract_data_result(module="A_SHARE", archive_file=None):
    module_fact = load_module_fact(module)
    result = _base_result(module, archive_file)
    if not module_fact:
        return result
    result["week_id"] = module_fact.get("week_id")
    result["partial_week"] = module_fact.get("partial_week")
    completeness = module_fact.get("module_completeness") or {}
    confidence = module_fact.get("module_confidence") or {}
    result["module_completeness"] = completeness.get("status")
    result["module_confidence"] = confidence.get("level")

    dates = {"index_return": [], "market_turnover": [], "valuation": [],
             "yield": [], "market_indicator": [], "vix": [], "dollar": []}
    for fact in module_fact.get("facts", []):
        fact_type = fact.get("type")
        if fact_type == "index_return" and fact.get("current_week_last_trade_date"):
            dates["index_return"].append(fact["current_week_last_trade_date"])
        elif fact_type == "market_turnover" and fact.get("latest_trade_date"):
            dates["market_turnover"].append(fact["latest_trade_date"])
        elif fact_type == "valuation" and fact.get("latest_observation_date"):
            dates["valuation"].append(fact["latest_observation_date"])
        elif fact_type == "yield" and fact.get("latest_observation_date"):
            dates["yield"].append(fact["latest_observation_date"])
        elif fact_type == "market_indicator" and fact.get("latest_observation_date"):
            key = "vix" if fact.get("indicator") == "VIX" else "dollar"
            dates[key].append(fact["latest_observation_date"])

    if module == "US_EQUITY":
        result["latest_us_trade_date"] = max(dates["index_return"]) if dates["index_return"] else None
        result["latest_yield_date"] = max(dates["yield"]) if dates["yield"] else None
        result["latest_dollar_index_date"] = max(dates["dollar"]) if dates["dollar"] else None
        result["latest_vix_date"] = max(dates["vix"]) if dates["vix"] else None
        result["latest_valuation_date"] = max(dates["valuation"]) if dates["valuation"] else None
    else:
        result["latest_trade_date"] = max(dates["index_return"]) if dates["index_return"] else None
        result["latest_turnover_date"] = max(dates["market_turnover"]) if dates["market_turnover"] else None
        result["latest_valuation_date"] = max(dates["valuation"]) if dates["valuation"] else None
    return result


def latest_trade_key(module):
    return "latest_us_trade_date" if module == "US_EQUITY" else "latest_trade_date"


def output_dates_from_result(data_result, module="A_SHARE"):
    if module == "US_EQUITY":
        keys = ("latest_us_trade_date", "latest_yield_date", "latest_dollar_index_date",
                "latest_vix_date", "latest_valuation_date")
    else:
        keys = ("latest_trade_date", "latest_turnover_date", "latest_valuation_date")
    return {key: data_result.get(key) for key in keys}

