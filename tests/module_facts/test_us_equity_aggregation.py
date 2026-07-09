from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from wir.scripts.module_facts.a_share_builder import assemble


REQUIRED = ["NASDAQ100", "SP500", "US10Y_NOMINAL_YIELD", "US10Y_REAL_YIELD",
            "US5Y_REAL_YIELD", "DOLLAR_INDEX", "VIX"]
OPTIONAL = ["NASDAQ100_VALUATION", "SP500_VALUATION"]


def index_payload(indicator, week_id="2026-W28", weekly_return=-0.0026, validation="PASS",
                  data_status="FRESH", partial=True):
    return {
        "type": "index_return", "indicator": indicator, "name": indicator,
        "asset_module": "US_EQUITY", "week_id": week_id,
        "current_week_last_trade_date": "2026-07-08", "current_week_close": 100.0,
        "previous_week_last_trade_date": "2026-07-02", "previous_week_close": 101.0,
        "weekly_return": weekly_return, "partial_week": partial,
        "primary_freshness_status": data_status, "historical_validation_status": validation,
        "source_authority": "NON_OFFICIAL_MARKET_SOURCE",
    }


def yield_payload(indicator, week_id="2026-W28", value=4.55, bp=6.0,
                  data_status="FRESH", partial=True):
    return {
        "type": "yield", "indicator": indicator, "name": indicator,
        "asset_module": "US_EQUITY", "week_id": week_id,
        "latest_observation_date": "2026-07-07", "latest_value_percent": value,
        "previous_week_observation_date": "2026-07-02",
        "previous_week_value_percent": value - bp / 100.0,
        "weekly_change_percentage_points": bp / 100.0, "weekly_change_basis_points": bp,
        "partial_week": partial, "data_status": data_status,
        "validation_status": "PRIMARY_ONLY", "source_authority": "OFFICIAL_GOVERNMENT",
    }


def market_payload(indicator, week_id="2026-W28", value=16.9, data_status="FRESH",
                   partial=True, authority="OFFICIAL_EXCHANGE", caliber="CBOE_VIX_INDEX"):
    return {
        "type": "market_indicator", "indicator": indicator, "name": indicator,
        "asset_module": "US_EQUITY", "week_id": week_id, "caliber": caliber,
        "latest_observation_date": "2026-07-08", "latest_value": value,
        "previous_week_observation_date": "2026-07-02", "previous_week_value": value - 1,
        "weekly_change": 1.0, "weekly_return": 0.05, "partial_week": partial,
        "data_status": data_status, "validation_status": "PRIMARY_ONLY",
        "source_authority": authority,
    }


def default_payloads():
    return {
        "NASDAQ100": index_payload("NASDAQ100"),
        "SP500": index_payload("SP500"),
        "US10Y_NOMINAL_YIELD": yield_payload("US10Y_NOMINAL_YIELD"),
        "US10Y_REAL_YIELD": yield_payload("US10Y_REAL_YIELD", value=2.30, bp=4.0),
        "US5Y_REAL_YIELD": yield_payload("US5Y_REAL_YIELD", value=1.99, bp=0.0),
        # 美元指数为已知发布滞后序列：观察落在上一周、非部分周
        "DOLLAR_INDEX": market_payload("DOLLAR_INDEX", week_id="2026-W27", value=120.69,
                                       partial=False, authority="OFFICIAL_GOVERNMENT",
                                       caliber="FED_BROAD_NOMINAL_DOLLAR_INDEX"),
        "VIX": market_payload("VIX"),
    }


def build(payloads, requested_week_id=None):
    tmp = Path(tempfile.mkdtemp())
    indicators_cfg = {}
    for name in REQUIRED + OPTIONAL:
        cfg = {
            "type": ("index_return" if name in ("NASDAQ100", "SP500")
                     else "yield" if "YIELD" in name
                     else "valuation" if name.endswith("_VALUATION")
                     else "market_indicator"),
            "name": name,
            "fact_path": "facts/us_equity_weekly/%s.json" % name,
            "source_authority": "UNKNOWN",
        }
        if "YIELD" in name or name == "DOLLAR_INDEX":
            cfg["week_lag_tolerant"] = True
        indicators_cfg[name] = cfg
    requirements = {"US_EQUITY": {
        "required_indicators": REQUIRED,
        "optional_indicators": OPTIONAL,
        "indicators": indicators_cfg,
    }}
    req_path = tmp / "requirements.json"
    req_path.write_text(json.dumps(requirements), encoding="utf-8")
    facts_dir = tmp / "facts" / "us_equity_weekly"
    facts_dir.mkdir(parents=True)
    for name, payload in payloads.items():
        if payload is not None:
            (facts_dir / ("%s.json" % name)).write_text(
                json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return assemble("US_EQUITY", week_id=requested_week_id,
                    requirements_path=req_path, data_dir=tmp)


class UsEquityAggregationTests(unittest.TestCase):
    def test_all_required_valid_is_complete(self):
        module, meta = build(default_payloads())
        comp = module["module_completeness"]
        self.assertEqual(comp["status"], "COMPLETE")
        self.assertEqual(comp["required_count"], 7)
        self.assertEqual(comp["available_count"], 7)
        self.assertEqual(module["week_id"], "2026-W28")
        self.assertEqual(meta["conflicts"], [])

    def test_lagged_dollar_week_not_a_conflict(self):
        module, meta = build(default_payloads())
        self.assertEqual(meta["conflicts"], [])
        self.assertNotIn("partial_week is inconsistent", " ".join(meta["warnings"]))
        fact = next(f for f in module["facts"] if f["indicator"] == "DOLLAR_INDEX")
        self.assertFalse(fact.get("week_id_conflict", False))

    def test_index_week_conflict_still_detected(self):
        payloads = default_payloads()
        payloads["SP500"] = index_payload("SP500", week_id="2026-W27")
        module, meta = build(payloads)
        self.assertTrue(meta["conflicts"])
        self.assertEqual(meta["conflicts"][0]["indicator"], "SP500")

    def test_missing_required_is_partial(self):
        payloads = default_payloads()
        payloads["VIX"] = None
        module, _ = build(payloads)
        comp = module["module_completeness"]
        self.assertEqual(comp["status"], "PARTIAL")
        self.assertIn("VIX", comp["missing_indicators"])

    def test_stale_required_is_partial(self):
        payloads = default_payloads()
        payloads["NASDAQ100"] = index_payload("NASDAQ100", data_status="STALE")
        module, _ = build(payloads)
        self.assertIn("NASDAQ100", module["module_completeness"]["failed_indicators"])
        self.assertEqual(module["module_completeness"]["status"], "PARTIAL")

    def test_optional_valuation_missing_does_not_degrade(self):
        module, _ = build(default_payloads())  # 估值文件不存在
        comp = module["module_completeness"]
        self.assertEqual(comp["status"], "COMPLETE")
        self.assertNotIn("NASDAQ100_VALUATION", comp["missing_indicators"])
        indicators = [f["indicator"] for f in module["facts"]]
        self.assertNotIn("NASDAQ100_VALUATION", indicators)

    def test_confidence_medium_with_official_primary_only(self):
        module, _ = build(default_payloads())
        conf = module["module_confidence"]
        self.assertEqual(conf["level"], "MEDIUM")
        self.assertTrue(any("official primary-only" in r for r in conf["reasons"]))

    def test_partial_week_flag(self):
        module, _ = build(default_payloads())
        self.assertTrue(module["partial_week"])

    def test_yield_fields_pass_through(self):
        module, _ = build(default_payloads())
        fact = next(f for f in module["facts"] if f["indicator"] == "US10Y_REAL_YIELD")
        self.assertEqual(fact["latest_value_percent"], 2.30)
        self.assertEqual(fact["weekly_change_basis_points"], 4.0)
        self.assertEqual(fact["source_authority"], "OFFICIAL_GOVERNMENT")


if __name__ == "__main__":
    unittest.main()
