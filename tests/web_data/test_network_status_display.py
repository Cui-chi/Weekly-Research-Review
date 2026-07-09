from __future__ import annotations

import unittest

from wir.web.data_adapter.builder import _execution_summary


def base_execution(status="SUCCESS"):
    return {
        "execution_id": "e1", "job_name": "A_SHARE_DAILY_REFRESH", "trigger_type": "SCHEDULED",
        "status": status, "started_at": "t", "finished_at": "t", "duration_ms": 1, "exit_code": 0,
        "data_result": {}, "steps": [], "warnings": [], "errors": [],
        "retry_info": {"retry_policy": "x", "retry_count": 0, "max_retries": 3,
                       "retry_delays_minutes": [10, 30, 60], "last_retry_at": None,
                       "next_retry_at": None, "retry_reason": None, "waiting_for_network": False,
                       "waiting_for_catch_up": False, "parent_execution_id": None,
                       "root_execution_id": "e1"},
        "network_check": {"network_available": True, "dns_available": True,
                          "general_https_available": True, "reachable_targets": [],
                          "unreachable_targets": [], "module_targets_reachable": 2,
                          "module_targets_total": 3, "checked_at": "t", "duration_ms": 5,
                          "error_code": None, "message": "网络可用"},
        "catch_up_info": {"catch_up_for_execution_ids": [], "catch_up_result": None,
                          "catch_up_completed_at": None},
    }


class ExecutionSummaryDisplayTests(unittest.TestCase):
    def test_success_has_no_friendly_message(self):
        summary = _execution_summary(base_execution())
        self.assertIsNone(summary["friendly_message"])

    def test_network_unavailable_shows_friendly_message_not_raw(self):
        execution = base_execution(status="SKIPPED")
        execution["retry_info"]["retry_reason"] = "NETWORK_UNAVAILABLE"
        execution["retry_info"]["waiting_for_network"] = True
        execution["errors"] = ["<urlopen error [Errno 8] nodename nor servname provided, or not known>"]
        summary = _execution_summary(execution)
        self.assertEqual(summary["friendly_message"], "当前无可用网络，任务等待重试")
        self.assertNotIn("nodename", summary["friendly_message"])
        # 原始异常仍保留在 errors 中（详情可查），但不是主提示
        self.assertIn("nodename", summary["errors"][0])

    def test_retry_progress_fields_present(self):
        execution = base_execution(status="SKIPPED")
        execution["retry_info"].update({"retry_count": 1, "max_retries": 3,
                                        "waiting_for_network": True,
                                        "next_retry_at": "2026-07-09T09:20:00+08:00"})
        summary = _execution_summary(execution)
        self.assertEqual(summary["retry_info"]["retry_count"], 1)
        self.assertEqual(summary["retry_info"]["max_retries"], 3)
        self.assertEqual(summary["retry_info"]["next_retry_at"], "2026-07-09T09:20:00+08:00")

    def test_catch_up_success_result_exposed(self):
        execution = base_execution()
        execution["catch_up_info"] = {
            "catch_up_for_execution_ids": ["p1", "p2"],
            "catch_up_result": "SUCCESS",
            "catch_up_completed_at": "2026-07-09T09:15:00+08:00",
        }
        summary = _execution_summary(execution)
        self.assertEqual(summary["catch_up_info"]["catch_up_for_execution_ids"], ["p1", "p2"])
        self.assertEqual(summary["catch_up_info"]["catch_up_result"], "SUCCESS")

    def test_old_execution_without_new_fields_does_not_crash(self):
        # 兼容早于本次改动生成的执行记录（没有 retry_info/network_check/catch_up_info）
        execution = base_execution()
        del execution["retry_info"]
        del execution["network_check"]
        del execution["catch_up_info"]
        summary = _execution_summary(execution)
        self.assertEqual(summary["retry_info"], {})
        self.assertEqual(summary["network_check"], {})
        self.assertIsNone(summary["friendly_message"])

    def test_load_error_execution_still_handled(self):
        summary = _execution_summary({"_load_error": "boom"})
        self.assertFalse(summary["ok"])
        self.assertEqual(summary["error"], "boom")


if __name__ == "__main__":
    unittest.main()
