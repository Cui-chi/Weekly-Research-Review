from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import wir.scripts.jobs.config as jobs_config
import wir.scripts.jobs.execution_store as execution_store
import wir.scripts.jobs.retry_policy as retry_policy
from wir.scripts.jobs.errors import NetworkPrecheckFailed
from wir.scripts.jobs.time_utils import SHANGHAI_TZ


def make_policy(max_retries=3, delays=(10, 30, 60)):
    return {
        "network_check": {"timeout_seconds": 1, "overall_timeout_seconds": 2,
                          "general_targets": [], "module_targets": {}},
        "retry": {"max_retries": max_retries, "delays_minutes": list(delays)},
        "network_window": {"offline_start": "18:00", "online_start": "09:00", "timezone": "Asia/Shanghai"},
    }


def network_ok():
    return {"network_available": True, "dns_available": True, "general_https_available": True,
            "reachable_targets": [], "unreachable_targets": [], "module_targets_reachable": 0,
            "module_targets_total": 0, "checked_at": "t", "duration_ms": 1,
            "error_code": None, "message": "网络可用"}


def network_down(error_code="NETWORK_UNAVAILABLE"):
    return {"network_available": False, "dns_available": error_code != "DNS_RESOLUTION_FAILED",
            "general_https_available": False, "reachable_targets": [], "unreachable_targets": [],
            "module_targets_reachable": 0, "module_targets_total": 0, "checked_at": "t",
            "duration_ms": 1, "error_code": error_code, "message": "无网络"}


class RetryPolicyTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.executions_dir = self.tmp / "executions"
        self.summaries_dir = self.tmp / "summaries"
        self.latest_json = self.tmp / "latest.json"
        self.lock_file = self.tmp / "test.lock"

        patchers = [
            mock.patch.object(jobs_config, "EXECUTIONS_DIR", self.executions_dir),
            mock.patch.object(jobs_config, "SUMMARIES_DIR", self.summaries_dir),
            mock.patch.object(execution_store, "EXECUTIONS_DIR", self.executions_dir),
            mock.patch.object(execution_store, "SUMMARIES_DIR", self.summaries_dir),
            mock.patch.object(jobs_config, "MODULE_LOCKS", {"A_SHARE": self.lock_file, "US_EQUITY": self.lock_file}),
            # MUST patch MODULE_LATEST too: finish_execution() writes latest.json via
            # latest_json_for(module) -> MODULE_LATEST[module]. Without this, every test
            # run here silently overwrites the REAL wir/data/jobs/latest.json on disk.
            mock.patch.object(jobs_config, "MODULE_LATEST",
                              {"A_SHARE": self.latest_json, "US_EQUITY": self.tmp / "latest_us_equity.json"}),
            mock.patch("wir.web.data_adapter.builder.write_web_data", return_value=(None, [])),
        ]
        for p in patchers:
            p.start()
            self.addCleanup(p.stop)

        self.sleeper_calls = []
        self.sleeper = lambda seconds: self.sleeper_calls.append(seconds)
        self._now = datetime(2026, 7, 9, 9, 10, tzinfo=SHANGHAI_TZ)
        self.clock = lambda: self._now


class NormalRunTests(RetryPolicyTestBase):
    def test_first_attempt_success_no_retry(self):
        def steps(execution, module):
            execution["steps"].append({"step": "PRECHECK", "status": "SUCCESS", "started_at": "t",
                                       "finished_at": "t", "duration_ms": 1, "message": "ok",
                                       "error_code": None, "retry_count": 0, "input_dates": {},
                                       "output_dates": {}, "output_files": [], "warnings": [], "errors": []})

        with mock.patch.object(retry_policy, "run_network_precheck", return_value=network_ok()):
            final = retry_policy.run_with_retry("A_SHARE_DAILY_REFRESH", "MANUAL", "A_SHARE", steps,
                                                policy=make_policy(), sleeper=self.sleeper, clock=self.clock)
        self.assertEqual(final["status"], "SUCCESS")
        self.assertEqual(final["retry_info"]["retry_count"], 0)
        self.assertEqual(self.sleeper_calls, [])
        # A lone successful attempt is trivially its own root; no chain to link.
        self.assertEqual(final["retry_info"]["root_execution_id"], final["execution_id"])
        self.assertIsNone(final["retry_info"]["parent_execution_id"])


class NetworkDownTests(RetryPolicyTestBase):
    def test_network_down_then_up_second_attempt(self):
        precheck_results = [network_down(), network_ok()]

        def steps(execution, module):
            execution["steps"].append({"step": "PRECHECK", "status": "SUCCESS", "started_at": "t",
                                       "finished_at": "t", "duration_ms": 1, "message": "ok",
                                       "error_code": None, "retry_count": 0, "input_dates": {},
                                       "output_dates": {}, "output_files": [], "warnings": [], "errors": []})

        with mock.patch.object(retry_policy, "run_network_precheck", side_effect=precheck_results):
            final = retry_policy.run_with_retry("A_SHARE_DAILY_REFRESH", "SCHEDULED", "A_SHARE", steps,
                                                policy=make_policy(), sleeper=self.sleeper, clock=self.clock)
        self.assertEqual(final["status"], "SUCCESS")
        self.assertEqual(final["retry_info"]["retry_count"], 1)
        self.assertEqual(final["trigger_type"], "RETRY")
        self.assertEqual(self.sleeper_calls, [10 * 60])  # first delay only

    def test_network_down_all_attempts_exhausted(self):
        with mock.patch.object(retry_policy, "run_network_precheck", return_value=network_down()):
            final = retry_policy.run_with_retry("A_SHARE_DAILY_REFRESH", "SCHEDULED", "A_SHARE",
                                                lambda e, module: None, policy=make_policy(),
                                                sleeper=self.sleeper, clock=self.clock)
        self.assertEqual(final["status"], "SKIPPED")
        self.assertEqual(final["retry_info"]["retry_count"], 3)
        self.assertTrue(final["retry_info"]["waiting_for_network"])
        self.assertTrue(final["retry_info"]["waiting_for_catch_up"])
        # 首次 + 3 次重试 = 4 次尝试，但仅重试之间才 sleep = 3 次
        self.assertEqual(self.sleeper_calls, [600, 1800, 3600])

    def test_delay_sequence_matches_config(self):
        with mock.patch.object(retry_policy, "run_network_precheck", return_value=network_down()):
            retry_policy.run_with_retry("A_SHARE_DAILY_REFRESH", "SCHEDULED", "A_SHARE",
                                        lambda e, module: None,
                                        policy=make_policy(delays=(5, 15, 45)),
                                        sleeper=self.sleeper, clock=self.clock)
        self.assertEqual(self.sleeper_calls, [300, 900, 2700])

    def test_no_real_sleep_happens(self):
        # 单元测试绝不真实等待：注入的 sleeper 只是记录调用，不阻塞
        import time
        started = time.time()
        with mock.patch.object(retry_policy, "run_network_precheck", return_value=network_down()):
            retry_policy.run_with_retry("A_SHARE_DAILY_REFRESH", "SCHEDULED", "A_SHARE",
                                        lambda e, module: None, policy=make_policy(),
                                        sleeper=self.sleeper, clock=self.clock)
        self.assertLess(time.time() - started, 2.0)

    def test_dns_failure_reason_recorded(self):
        with mock.patch.object(retry_policy, "run_network_precheck",
                               return_value=network_down("DNS_RESOLUTION_FAILED")):
            final = retry_policy.run_with_retry("A_SHARE_DAILY_REFRESH", "SCHEDULED", "A_SHARE",
                                                lambda e, module: None,
                                                policy=make_policy(max_retries=0),
                                                sleeper=self.sleeper, clock=self.clock)
        self.assertEqual(final["retry_info"]["retry_reason"], "DNS_RESOLUTION_FAILED")
        self.assertNotEqual(final["status"], "FAILED")  # 无网不得判为数据源失败


class SourceLevelRetryTests(RetryPolicyTestBase):
    def test_source_timeout_retries_then_succeeds(self):
        import socket
        attempts = {"n": 0}

        def steps(execution, module):
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise socket.timeout("timed out")
            execution["steps"].append({"step": "PRECHECK", "status": "SUCCESS", "started_at": "t",
                                       "finished_at": "t", "duration_ms": 1, "message": "ok",
                                       "error_code": None, "retry_count": 0, "input_dates": {},
                                       "output_dates": {}, "output_files": [], "warnings": [], "errors": []})

        with mock.patch.object(retry_policy, "run_network_precheck", return_value=network_ok()):
            final = retry_policy.run_with_retry("A_SHARE_DAILY_REFRESH", "MANUAL", "A_SHARE", steps,
                                                policy=make_policy(), sleeper=self.sleeper, clock=self.clock)
        self.assertEqual(final["status"], "SUCCESS")
        self.assertEqual(final["retry_info"]["retry_count"], 1)
        self.assertEqual(self.sleeper_calls, [600])
        self.assertFalse(final["retry_info"]["waiting_for_network"])  # 网络正常，非无网重试

    def test_all_source_retries_exhausted_marks_failed(self):
        import socket

        def steps(execution, module):
            raise socket.timeout("timed out")

        with mock.patch.object(retry_policy, "run_network_precheck", return_value=network_ok()):
            final = retry_policy.run_with_retry("A_SHARE_DAILY_REFRESH", "MANUAL", "A_SHARE", steps,
                                                policy=make_policy(), sleeper=self.sleeper, clock=self.clock)
        self.assertEqual(final["status"], "FAILED")
        self.assertEqual(final["retry_info"]["retry_count"], 3)
        self.assertTrue(final["retry_info"]["waiting_for_catch_up"])

    def test_non_retryable_source_error_fails_immediately(self):
        def steps(execution, module):
            raise ValueError("some field is malformed")

        with mock.patch.object(retry_policy, "run_network_precheck", return_value=network_ok()):
            final = retry_policy.run_with_retry("A_SHARE_DAILY_REFRESH", "MANUAL", "A_SHARE", steps,
                                                policy=make_policy(), sleeper=self.sleeper, clock=self.clock)
        self.assertEqual(final["status"], "FAILED")
        self.assertEqual(final["retry_info"]["retry_count"], 0)
        self.assertEqual(self.sleeper_calls, [])  # 不重试解析失败


class RootParentChainTests(RetryPolicyTestBase):
    def test_root_and_parent_ids_link_correctly(self):
        precheck_results = [network_down(), network_down(), network_ok()]

        def steps(execution, module):
            execution["steps"].append({"step": "PRECHECK", "status": "SUCCESS", "started_at": "t",
                                       "finished_at": "t", "duration_ms": 1, "message": "ok",
                                       "error_code": None, "retry_count": 0, "input_dates": {},
                                       "output_dates": {}, "output_files": [], "warnings": [], "errors": []})

        with mock.patch.object(retry_policy, "run_network_precheck", side_effect=precheck_results):
            final = retry_policy.run_with_retry("A_SHARE_DAILY_REFRESH", "SCHEDULED", "A_SHARE", steps,
                                                policy=make_policy(), sleeper=self.sleeper, clock=self.clock)
        # 最终（第3次尝试）的 parent 应指向第2次尝试的 execution_id，root 指向第1次
        from wir.scripts.jobs.execution_store import list_executions
        all_execs = sorted(list_executions(job_prefix="A_SHARE"), key=lambda e: e["started_at"])
        self.assertEqual(len(all_execs), 3)
        root_id = all_execs[0]["execution_id"]
        for i, execution in enumerate(all_execs):
            self.assertEqual(execution["retry_info"]["root_execution_id"], root_id)
            if i == 0:
                self.assertIsNone(execution["retry_info"]["parent_execution_id"])
            else:
                self.assertEqual(execution["retry_info"]["parent_execution_id"], all_execs[i - 1]["execution_id"])
        self.assertEqual(final["execution_id"], all_execs[-1]["execution_id"])
        self.assertEqual(all_execs[0]["trigger_type"], "SCHEDULED")
        self.assertEqual(all_execs[1]["trigger_type"], "RETRY")
        self.assertEqual(all_execs[2]["trigger_type"], "RETRY")

    def test_each_retry_is_a_separate_execution_record(self):
        with mock.patch.object(retry_policy, "run_network_precheck", return_value=network_down()):
            retry_policy.run_with_retry("A_SHARE_DAILY_REFRESH", "SCHEDULED", "A_SHARE",
                                        lambda e, module: None, policy=make_policy(max_retries=2),
                                        sleeper=self.sleeper, clock=self.clock)
        from wir.scripts.jobs.execution_store import list_executions
        all_execs = list_executions(job_prefix="A_SHARE")
        self.assertEqual(len(all_execs), 3)  # 首次 + 2 次重试


class NextRetryAtTests(RetryPolicyTestBase):
    def test_next_retry_at_uses_injected_clock(self):
        # max_retries=1: attempt0 is not exhausted yet, so ITS record carries
        # next_retry_at; the final (attempt1) record is exhausted and won't.
        with mock.patch.object(retry_policy, "run_network_precheck", return_value=network_down()):
            retry_policy.run_with_retry("A_SHARE_DAILY_REFRESH", "SCHEDULED", "A_SHARE",
                                        lambda e, module: None,
                                        policy=make_policy(max_retries=1),
                                        sleeper=self.sleeper, clock=self.clock)
        from wir.scripts.jobs.execution_store import list_executions
        all_execs = sorted(list_executions(job_prefix="A_SHARE"), key=lambda e: e["retry_info"]["retry_count"])
        first_attempt = all_execs[0]
        expected = (self._now + timedelta(minutes=10)).isoformat()
        self.assertEqual(first_attempt["retry_info"]["next_retry_at"], expected)
        self.assertEqual(first_attempt["retry_info"]["last_retry_at"], self._now.isoformat())

    def test_max_retries_zero_never_schedules_a_retry(self):
        with mock.patch.object(retry_policy, "run_network_precheck", return_value=network_down()):
            final = retry_policy.run_with_retry("A_SHARE_DAILY_REFRESH", "SCHEDULED", "A_SHARE",
                                                lambda e, module: None,
                                                policy=make_policy(max_retries=0),
                                                sleeper=self.sleeper, clock=self.clock)
        self.assertIsNone(final["retry_info"]["next_retry_at"])
        self.assertEqual(self.sleeper_calls, [])


class OldDataPreservedTests(RetryPolicyTestBase):
    def test_previous_successful_execution_id_preserved_on_failure(self):
        def steps(execution, module):
            raise ValueError("bad data")

        with mock.patch.object(retry_policy, "run_network_precheck", return_value=network_ok()):
            final = retry_policy.run_with_retry("A_SHARE_DAILY_REFRESH", "MANUAL", "A_SHARE", steps,
                                                policy=make_policy(), sleeper=self.sleeper, clock=self.clock,
                                                previous_successful_execution_id="prior-success-id")
        self.assertEqual(final["previous_successful_execution_id"], "prior-success-id")


if __name__ == "__main__":
    unittest.main()
