from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import wir.scripts.module_facts.config as mf_config
from wir.web.data_adapter.builder import build_full_web_data, build_viewmodel, build_web_data


def us_module_dict(week_id="2026-W28"):
    return {
        "module": "US_EQUITY",
        "week_id": week_id,
        "period": {"start": "2026-07-06", "end": "2026-07-12"},
        "partial_week": True,
        "module_completeness": {"status": "COMPLETE", "required_count": 7, "available_count": 7,
                                "missing_indicators": [], "failed_indicators": []},
        "module_confidence": {"level": "MEDIUM", "reasons": ["r"]},
        "module_status": "COMPLETE",
        "facts": [
            {"type": "index_return", "indicator": "NASDAQ100", "name": "纳斯达克100",
             "weekly_return": -0.0026, "current_week_last_trade_date": "2026-07-08",
             "partial_week": True, "data_status": "FRESH", "validation_status": "PASS",
             "source_authority": "NON_OFFICIAL_MARKET_SOURCE"},
            {"type": "yield", "indicator": "US10Y_REAL_YIELD", "name": "美国10年期TIPS实际利率",
             "latest_value_percent": 2.30, "previous_week_value_percent": 2.26,
             "previous_week_observation_date": "2026-07-02",
             "weekly_change_percentage_points": 0.04, "weekly_change_basis_points": 4.0,
             "latest_observation_date": "2026-07-07", "partial_week": True,
             "data_status": "FRESH", "validation_status": "PRIMARY_ONLY",
             "source_authority": "OFFICIAL_GOVERNMENT"},
            {"type": "market_indicator", "indicator": "DOLLAR_INDEX", "name": "美联储广义美元指数",
             "caliber": "FED_BROAD_NOMINAL_DOLLAR_INDEX",
             "caliber_note": "美联储H.10广义名义美元指数，非ICE美元指数DXY",
             "latest_value": 120.69, "previous_week_value": 120.89,
             "previous_week_observation_date": "2026-06-26",
             "weekly_change": -0.20, "weekly_return": -0.0016,
             "latest_observation_date": "2026-07-02", "partial_week": False,
             "data_status": "FRESH", "validation_status": "PRIMARY_ONLY",
             "source_authority": "OFFICIAL_GOVERNMENT"},
        ],
        "generated_at": "2026-07-09T09:40:00+08:00",
        "builder_version": "1.0",
    }


class UsViewModelTests(unittest.TestCase):
    def test_yields_and_market_indicators_mapped(self):
        vm = build_viewmodel(us_module_dict())
        self.assertEqual(len(vm["yields"]), 1)
        self.assertEqual(vm["yields"][0]["weekly_change_basis_points"], 4.0)
        self.assertEqual(len(vm["market_indicators"]), 1)
        dollar = vm["market_indicators"][0]
        self.assertEqual(dollar["caliber"], "FED_BROAD_NOMINAL_DOLLAR_INDEX")
        self.assertIn("非ICE美元指数DXY", dollar["caliber_note"])
        self.assertEqual(vm["valuations"], [])  # 估值暂未接入，绝不出现0
        self.assertIsNone(vm["turnover"])

    def test_data_cutoff_uses_latest_of_all_dates(self):
        vm = build_viewmodel(us_module_dict())
        self.assertEqual(vm["module"]["data_cutoff"], "2026-07-08")


class FullWebDataTests(unittest.TestCase):
    def test_full_payload_contains_both_modules(self):
        data = build_full_web_data()
        self.assertEqual(data["available_modules"], ["A_SHARE", "US_EQUITY"])
        self.assertEqual(data["default_module"], "A_SHARE")
        self.assertIn("A_SHARE", data["modules"])
        self.assertIn("US_EQUITY", data["modules"])
        self.assertEqual(data["module_labels"]["US_EQUITY"], "美股")

    def test_automation_filtered_per_module(self):
        data = build_full_web_data()
        for module, payload in data["modules"].items():
            for execution in payload["automation"]["recent_executions"]:
                if execution.get("job_name"):
                    self.assertTrue(execution["job_name"].startswith(module),
                                    "%s 的任务记录混入了 %s" % (module, execution["job_name"]))

    def test_missing_us_module_file_not_fatal(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(mf_config, "MODULE_FACTS_DIR", Path(tmp)):
                data = build_web_data("US_EQUITY")
        self.assertFalse(data["current"]["ok"])
        self.assertIn("不存在", data["current"]["error"])

    def test_corrupt_us_module_file_not_fatal(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "us_equity_weekly.json"
            path.write_text("{broken", encoding="utf-8")
            with mock.patch.object(mf_config, "MODULE_FACTS_DIR", Path(tmp)):
                data = build_web_data("US_EQUITY")
        self.assertFalse(data["current"]["ok"])
        self.assertIn("JSON损坏", data["current"]["error"])


if __name__ == "__main__":
    unittest.main()
