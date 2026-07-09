from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import wir.scripts.module_facts.archive as archive_mod
import wir.scripts.module_facts.config as mf_config
from wir.scripts.module_facts.archive import archive_module
from wir.web.data_adapter.builder import build_viewmodel, build_web_data


def module_dict(week_id="2026-W28", completeness="COMPLETE", confidence="MEDIUM", partial=True):
    return {
        "module": "A_SHARE",
        "week_id": week_id,
        "period": {"start": "2026-07-06", "end": "2026-07-12"},
        "partial_week": partial,
        "module_completeness": {"status": completeness, "required_count": 5, "available_count": 5,
                                "missing_indicators": [], "failed_indicators": []},
        "module_confidence": {"level": confidence, "reasons": ["r1"]},
        "module_status": completeness,
        "facts": [
            {"type": "index_return", "indicator": "CSI300", "name": "沪深300",
             "weekly_return": -0.0103, "current_week_last_trade_date": "2026-07-07",
             "partial_week": True, "data_status": "FRESH",
             "validation_status": "PASS_WITH_STALE_BACKUP",
             "source_authority": "NON_OFFICIAL_MARKET_SOURCE"},
            {"type": "market_turnover", "indicator": "A_SHARE_TURNOVER", "name": "沪深两市股票成交额",
             "current_week_avg_amount_cny": 2.8e12, "previous_week_avg_amount_cny": 3.4e12,
             "wow_change": -0.17, "rolling_20d_avg_amount_cny": 3.2e12, "vs_20d_avg": -0.11,
             "current_week_trade_days": 2, "latest_trade_date": "2026-07-07",
             "partial_week": True, "data_status": "FRESH", "validation_status": "PRIMARY_ONLY",
             "source_authority": "OFFICIAL_EXCHANGE"},
            {"type": "valuation", "indicator": "CSI300_VALUATION", "name": "沪深300估值",
             "index_indicator": "CSI300", "pe_ttm": 14.45, "pb": None, "pb_status": "NOT_AVAILABLE",
             "previous_week_pe_ttm": 14.53, "previous_week_pb": None,
             "pe_weekly_change": -0.0055, "pb_weekly_change": None,
             "latest_observation_date": "2026-07-07",
             "partial_week": True, "data_status": "FRESH", "validation_status": "PRIMARY_ONLY",
             "source_authority": "OFFICIAL_INDEX_PROVIDER"},
        ],
        "generated_at": "2026-07-08T15:00:00+08:00",
        "builder_version": "1.0",
    }


class ViewModelTests(unittest.TestCase):
    def test_normal_mapping(self):
        vm = build_viewmodel(module_dict())
        self.assertEqual(vm["module"]["week_id"], "2026-W28")
        self.assertEqual(vm["module"]["completeness_status"], "COMPLETE")
        self.assertEqual(vm["module"]["confidence_level"], "MEDIUM")
        self.assertEqual(vm["module"]["data_cutoff"], "2026-07-07")
        self.assertEqual(len(vm["indices"]), 1)
        self.assertEqual(vm["indices"][0]["weekly_return"], -0.0103)
        self.assertEqual(vm["turnover"]["current_week_trade_days"], 2)
        self.assertEqual(len(vm["valuations"]), 1)
        self.assertEqual(len(vm["data_quality"]["indicators"]), 3)

    def test_missing_values_stay_none_never_zero(self):
        vm = build_viewmodel(module_dict())
        valuation = vm["valuations"][0]
        self.assertIsNone(valuation["pb"])
        self.assertIsNone(valuation["pb_weekly_change"])
        self.assertEqual(valuation["pb_status"], "NOT_AVAILABLE")

    def test_missing_sections_handled(self):
        payload = module_dict()
        payload["facts"] = []
        vm = build_viewmodel(payload)
        self.assertEqual(vm["indices"], [])
        self.assertIsNone(vm["turnover"])
        self.assertEqual(vm["valuations"], [])

    def test_partial_and_failed_status_pass_through(self):
        vm = build_viewmodel(module_dict(completeness="PARTIAL"))
        self.assertEqual(vm["module"]["completeness_status"], "PARTIAL")
        vm = build_viewmodel(module_dict(completeness="FAILED", confidence="UNKNOWN"))
        self.assertEqual(vm["module"]["completeness_status"], "FAILED")
        self.assertEqual(vm["module"]["confidence_level"], "UNKNOWN")


class WebDataTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.modules_dir = self.tmp / "modules"
        self.modules_dir.mkdir()
        patcher1 = mock.patch.object(mf_config, "MODULE_FACTS_DIR", self.modules_dir)
        patcher2 = mock.patch.object(archive_mod, "ARCHIVE_ROOT", self.tmp / "archive")
        patcher1.start(); patcher2.start()
        self.addCleanup(patcher1.stop); self.addCleanup(patcher2.stop)

    def _write_module(self, payload):
        (self.modules_dir / "a_share_weekly.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    def test_current_week_normal(self):
        self._write_module(module_dict())
        data = build_web_data("A_SHARE")
        self.assertTrue(data["current"]["ok"])
        self.assertEqual(data["current"]["viewmodel"]["module"]["week_id"], "2026-W28")

    def test_module_file_missing(self):
        data = build_web_data("A_SHARE")
        self.assertFalse(data["current"]["ok"])
        self.assertIn("不存在", data["current"]["error"])

    def test_module_json_corrupt(self):
        (self.modules_dir / "a_share_weekly.json").write_text("{broken", encoding="utf-8")
        data = build_web_data("A_SHARE")
        self.assertFalse(data["current"]["ok"])
        self.assertIn("JSON损坏", data["current"]["error"])

    def test_history_normal_and_empty(self):
        self._write_module(module_dict())
        self.assertEqual(build_web_data("A_SHARE")["history"], [])  # 归档为空
        archive_module("A_SHARE", module_dict=module_dict(partial=False))
        history = build_web_data("A_SHARE")["history"]
        self.assertEqual(len(history), 1)
        self.assertTrue(history[0]["ok"])
        self.assertEqual(history[0]["week_id"], "2026-W28")
        self.assertEqual(history[0]["version"], 1)
        self.assertIsNotNone(history[0]["viewmodel"])

    def test_corrupt_archive_flagged_not_fatal(self):
        self._write_module(module_dict())
        archive_dir = self.tmp / "archive" / "A_SHARE"
        archive_dir.mkdir(parents=True)
        (archive_dir / "2026-W27-v1.json").write_text("{broken", encoding="utf-8")
        data = build_web_data("A_SHARE")
        self.assertTrue(data["current"]["ok"])
        self.assertEqual(len(data["history"]), 1)
        self.assertFalse(data["history"][0]["ok"])
        self.assertIn("损坏", data["history"][0]["error"])


if __name__ == "__main__":
    unittest.main()
