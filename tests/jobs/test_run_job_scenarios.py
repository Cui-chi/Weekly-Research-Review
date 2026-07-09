from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import wir.scripts.jobs.config as jobs_config
import wir.scripts.jobs.execution_store as execution_store
import wir.scripts.jobs.run as jobs_run
from wir.scripts.jobs.time_utils import SHANGHAI_TZ
from datetime import datetime


def network_ok():
    return {"network_available": True, "dns_available": True, "general_https_available": True,
            "reachable_targets": [], "unreachable_targets": [], "module_targets_reachable": 0,
            "module_targets_total": 0, "checked_at": "t", "duration_ms": 1,
            "error_code": None, "message": "网络可用"}


def network_down():
    return {"network_available": False, "dns_available": False, "general_https_available": False,
            "reachable_targets": [], "unreachable_targets": ["https://a.example"],
            "module_targets_reachable": 0, "module_targets_total": 0, "checked_at": "t",
            "duration_ms": 1, "error_code": "DNS_RESOLUTION_FAILED", "message": "DNS解析失败"}


class RunJobScenarioTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        executions_dir = self.tmp / "executions"
        summaries_dir = self.tmp / "summaries"
        latest_a = self.tmp / "latest_a.json"
        latest_us = self.tmp / "latest_us.json"
        lock_a = self.tmp / "a.lock"
        lock_us = self.tmp / "us.lock"

        patchers = [
            mock.patch.object(jobs_config, "EXECUTIONS_DIR", executions_dir),
            mock.patch.object(jobs_config, "SUMMARIES_DIR", summaries_dir),
            mock.patch.object(execution_store, "EXECUTIONS_DIR", executions_dir),
            mock.patch.object(execution_store, "SUMMARIES_DIR", summaries_dir),
            mock.patch.object(jobs_config, "MODULE_LOCKS", {"A_SHARE": lock_a, "US_EQUITY": lock_us}),
            mock.patch.object(jobs_config, "MODULE_LATEST", {"A_SHARE": latest_a, "US_EQUITY": latest_us}),
            mock.patch("wir.web.data_adapter.builder.write_web_data", return_value=(None, [])),
        ]
        for p in patchers:
            p.start()
            self.addCleanup(p.stop)

        self.sleeper_calls = []
        self.sleeper = lambda seconds: self.sleeper_calls.append(seconds)
        self.fixed_now = datetime(2026, 7, 9, 9, 10, tzinfo=SHANGHAI_TZ)
        self.clock = lambda: self.fixed_now

    def test_scenario_network_down_marks_skipped_not_failed(self):
        with mock.patch("wir.scripts.jobs.retry_policy.run_network_precheck", return_value=network_down()):
            execution = jobs_run.run_job("A_SHARE_DAILY_REFRESH", "SCHEDULED",
                                         sleeper=self.sleeper, clock=self.clock,
                                         policy=self._policy(max_retries=0))
        self.assertEqual(execution["status"], "SKIPPED")
        self.assertNotEqual(execution["status"], "FAILED")
        self.assertEqual(execution["retry_info"]["retry_reason"], "DNS_RESOLUTION_FAILED")
        self.assertTrue(execution["retry_info"]["waiting_for_network"])

    def test_scenario_retry_exhausted_waiting_for_catch_up(self):
        with mock.patch("wir.scripts.jobs.retry_policy.run_network_precheck", return_value=network_down()):
            execution = jobs_run.run_job("US_EQUITY_DAILY_REFRESH", "SCHEDULED",
                                         sleeper=self.sleeper, clock=self.clock,
                                         policy=self._policy(max_retries=3, delays=(1, 1, 1)))
        self.assertEqual(execution["retry_info"]["retry_count"], 3)
        self.assertTrue(execution["retry_info"]["waiting_for_catch_up"])
        self.assertEqual(self.sleeper_calls, [60, 60, 60])

    def test_scenario_network_recovers_after_one_retry(self):
        results = [network_down(), network_ok()]
        with mock.patch("wir.scripts.jobs.retry_policy.run_network_precheck", side_effect=results), \
             mock.patch.object(jobs_run, "run_daily_steps") as fake_steps:
            fake_steps.side_effect = lambda execution, module: execution["steps"].append({
                "step": "PRECHECK", "status": "SUCCESS", "started_at": "t", "finished_at": "t",
                "duration_ms": 1, "message": "ok", "error_code": None, "retry_count": 0,
                "input_dates": {}, "output_dates": {}, "output_files": [], "warnings": [], "errors": []})
            execution = jobs_run.run_job("A_SHARE_DAILY_REFRESH", "SCHEDULED",
                                         sleeper=self.sleeper, clock=self.clock,
                                         policy=self._policy(max_retries=3))
        self.assertEqual(execution["status"], "SUCCESS")
        self.assertEqual(execution["retry_info"]["retry_count"], 1)
        fake_steps.assert_called_once()

    def test_dry_run_bypasses_network_entirely(self):
        with mock.patch("wir.scripts.jobs.retry_policy.run_network_precheck") as precheck_mock, \
             mock.patch.object(jobs_run, "run_weekly_steps") as fake_weekly:
            fake_weekly.side_effect = lambda execution, **kwargs: execution["steps"].append({
                "step": "PRECHECK", "status": "SUCCESS", "started_at": "t", "finished_at": "t",
                "duration_ms": 1, "message": "ok", "error_code": None, "retry_count": 0,
                "input_dates": {}, "output_dates": {}, "output_files": [], "warnings": [], "errors": []})
            execution = jobs_run.run_job("A_SHARE_WEEKLY_ARCHIVE", "MANUAL", dry_run=True, clock=self.clock)
        precheck_mock.assert_not_called()
        self.assertEqual(execution["status"], "SUCCESS")

    def test_validate_only_bypasses_network_and_retry(self):
        with mock.patch("wir.scripts.jobs.retry_policy.run_network_precheck") as precheck_mock:
            execution = jobs_run.run_job("A_SHARE_DAILY_REFRESH", "MANUAL", validate_only=True, clock=self.clock)
        precheck_mock.assert_not_called()
        self.assertEqual(execution["status"], "SKIPPED")

    def test_catch_up_no_gap_bypasses_network(self):
        with mock.patch("wir.scripts.jobs.retry_policy.run_network_precheck") as precheck_mock, \
             mock.patch("wir.scripts.jobs.run.needs_catch_up", return_value=(False, "no gap")):
            execution = jobs_run.run_job("A_SHARE_DAILY_REFRESH", "CATCH_UP", clock=self.clock)
        precheck_mock.assert_not_called()
        self.assertEqual(execution["status"], "SKIPPED")

    def test_a_share_and_us_equity_do_not_share_execution_history(self):
        with mock.patch("wir.scripts.jobs.retry_policy.run_network_precheck", return_value=network_down()):
            jobs_run.run_job("A_SHARE_DAILY_REFRESH", "SCHEDULED", sleeper=self.sleeper,
                             clock=self.clock, policy=self._policy(max_retries=0))
            jobs_run.run_job("US_EQUITY_DAILY_REFRESH", "SCHEDULED", sleeper=self.sleeper,
                             clock=self.clock, policy=self._policy(max_retries=0))
        from wir.scripts.jobs.execution_store import list_executions
        a_execs = list_executions(job_prefix="A_SHARE")
        us_execs = list_executions(job_prefix="US_EQUITY")
        self.assertEqual(len(a_execs), 1)
        self.assertEqual(len(us_execs), 1)

    def _policy(self, max_retries=3, delays=(10, 30, 60)):
        return {
            "network_check": {"timeout_seconds": 1, "overall_timeout_seconds": 2,
                              "general_targets": [], "module_targets": {}},
            "retry": {"max_retries": max_retries, "delays_minutes": list(delays)},
            "network_window": {"offline_start": "18:00", "online_start": "09:00",
                               "timezone": "Asia/Shanghai"},
        }


if __name__ == "__main__":
    unittest.main()
