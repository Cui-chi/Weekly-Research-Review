from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from wir.scripts.jobs import config as jobs_config
from wir.scripts.jobs import lock
from wir.scripts.jobs.catch_up import needs_catch_up
from wir.scripts.jobs.models import empty_data_result
from wir.scripts.jobs.data_result import latest_trade_key, output_dates_from_result


class JobConfigTests(unittest.TestCase):
    def test_module_for_job(self):
        self.assertEqual(jobs_config.module_for_job("US_EQUITY_DAILY_REFRESH"), "US_EQUITY")
        self.assertEqual(jobs_config.module_for_job("US_EQUITY_WEEKLY_ARCHIVE"), "US_EQUITY")
        self.assertEqual(jobs_config.module_for_job("A_SHARE_DAILY_REFRESH"), "A_SHARE")
        with self.assertRaises(ValueError):
            jobs_config.module_for_job("GOLD_DAILY_REFRESH")

    def test_us_steps_follow_spec_order(self):
        self.assertEqual(jobs_config.steps_for_module("US_EQUITY"), (
            "PRECHECK", "INDEX_FETCH", "YIELD_FETCH", "DOLLAR_FETCH", "VIX_FETCH",
            "VALUATION_FETCH", "FACTS_BUILD", "MODULE_BUILD", "ARCHIVE",
            "WEB_DATA_BUILD", "POST_VALIDATION"))

    def test_module_isolation_paths(self):
        self.assertNotEqual(jobs_config.lock_file_for("A_SHARE"),
                            jobs_config.lock_file_for("US_EQUITY"))
        self.assertNotEqual(jobs_config.latest_json_for("A_SHARE"),
                            jobs_config.latest_json_for("US_EQUITY"))
        # A股沿用原路径，保持向后兼容
        self.assertEqual(jobs_config.latest_json_for("A_SHARE"), jobs_config.LATEST_JSON)
        self.assertEqual(str(jobs_config.lock_file_for("A_SHARE")).split("/")[-1],
                         "a_share_wir.lock")

    def test_us_data_result_fields(self):
        result = empty_data_result("US_EQUITY")
        for key in ("latest_us_trade_date", "latest_yield_date", "latest_dollar_index_date",
                    "latest_vix_date", "latest_valuation_date", "module_completeness",
                    "module_confidence", "archive_created"):
            self.assertIn(key, result)
        self.assertNotIn("latest_turnover_date", result)
        self.assertEqual(latest_trade_key("US_EQUITY"), "latest_us_trade_date")

    def test_output_dates_per_module(self):
        data = {"latest_us_trade_date": "2026-07-08", "latest_yield_date": "2026-07-07",
                "latest_dollar_index_date": "2026-07-02", "latest_vix_date": "2026-07-08",
                "latest_valuation_date": None, "latest_trade_date": "SHOULD_NOT_APPEAR"}
        out = output_dates_from_result(data, "US_EQUITY")
        self.assertEqual(out["latest_us_trade_date"], "2026-07-08")
        self.assertNotIn("latest_trade_date", out)


class ParallelLockIsolationTests(unittest.TestCase):
    def test_modules_lock_independently(self):
        with tempfile.TemporaryDirectory() as tmp:
            a_lock = Path(tmp) / "a_share_wir.lock"
            us_lock = Path(tmp) / "us_equity_wir.lock"
            # A股持锁时美股可以并行获取自己的锁
            self.assertTrue(lock.acquire_lock("a-1", lock_file=a_lock))
            self.assertTrue(lock.acquire_lock("us-1", lock_file=us_lock))
            # 同一模块内不允许并发
            with mock.patch.object(lock, "_pid_alive", return_value=True):
                with self.assertRaises(lock.LockBusy):
                    lock.acquire_lock("us-2", lock_file=us_lock)
            self.assertTrue(lock.release_lock("us-1", lock_file=us_lock))
            self.assertTrue(lock.release_lock("a-1", lock_file=a_lock))

    def test_stale_us_lock_cleaned(self):
        with tempfile.TemporaryDirectory() as tmp:
            us_lock = Path(tmp) / "us_equity_wir.lock"
            us_lock.write_text(json.dumps({"pid": 999999, "execution_id": "old",
                                           "started_at": "2020-01-01T00:00:00+08:00"}))
            with mock.patch.object(lock, "_pid_alive", return_value=False):
                self.assertTrue(lock.acquire_lock("us-new", lock_file=us_lock))


class UsCatchUpTests(unittest.TestCase):
    def test_no_previous_success(self):
        with mock.patch("wir.scripts.jobs.catch_up.latest_successful_execution", return_value=None):
            needed, reason = needs_catch_up("US_EQUITY")
        self.assertTrue(needed)

    def test_no_gap_uses_us_trade_date(self):
        previous = {"data_result": {"latest_us_trade_date": "2026-07-08"}}
        with mock.patch("wir.scripts.jobs.catch_up.latest_successful_execution", return_value=previous), \
             mock.patch("wir.scripts.jobs.catch_up.extract_data_result",
                        return_value={"latest_us_trade_date": "2026-07-08"}):
            needed, _ = needs_catch_up("US_EQUITY")
        self.assertFalse(needed)

    def test_gap_detected(self):
        previous = {"data_result": {"latest_us_trade_date": "2026-07-07"}}
        with mock.patch("wir.scripts.jobs.catch_up.latest_successful_execution", return_value=previous), \
             mock.patch("wir.scripts.jobs.catch_up.extract_data_result",
                        return_value={"latest_us_trade_date": "2026-07-08"}):
            needed, _ = needs_catch_up("US_EQUITY")
        self.assertTrue(needed)


class UsWeeklyDryRunTests(unittest.TestCase):
    def test_dry_run_creates_no_archive_and_reports_precheck(self):
        from wir.scripts.jobs.models import new_execution
        from wir.scripts.jobs.run_weekly_us import run_weekly_us_steps

        execution = new_execution("test-dry", "US_EQUITY_WEEKLY_ARCHIVE", "MANUAL", ".",
                                  module="US_EQUITY")
        module_fact = {"partial_week": True,
                       "module_completeness": {"status": "COMPLETE"}}
        with mock.patch("wir.scripts.jobs.run_weekly_us.save_execution"), \
             mock.patch("wir.scripts.jobs.run_weekly_us.extract_data_result",
                        return_value=empty_data_result("US_EQUITY")), \
             mock.patch("wir.scripts.jobs.run_weekly_us.load_module_fact",
                        return_value=module_fact), \
             mock.patch("wir.scripts.pipeline.run.stage_web_data"):
            run_weekly_us_steps(execution, dry_run=True)
        steps = {s["step"]: s for s in execution["steps"]}
        self.assertEqual(steps["ARCHIVE"]["status"], "SKIPPED")
        self.assertIn("partial_week=true would block archive", steps["ARCHIVE"]["message"])
        self.assertFalse(execution["data_result"]["archive_created"])


if __name__ == "__main__":
    unittest.main()
