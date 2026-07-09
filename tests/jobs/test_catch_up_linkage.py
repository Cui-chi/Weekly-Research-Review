from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import wir.scripts.jobs.config as jobs_config
import wir.scripts.jobs.execution_store as execution_store
from wir.scripts.jobs.catch_up import apply_catch_up_linkage, find_unresolved_network_executions
from wir.scripts.jobs.execution_store import save_execution


def execution(execution_id, started_at, status, waiting_for_catch_up=False, job="A_SHARE_DAILY_REFRESH"):
    return {
        "execution_id": execution_id, "job_name": job, "trigger_type": "SCHEDULED",
        "status": status, "started_at": started_at, "finished_at": started_at,
        "duration_ms": 1, "exit_code": 0, "steps": [], "data_result": {},
        "warnings": [], "errors": [], "previous_successful_execution_id": None,
        "network_check": None,
        "retry_info": {"retry_policy": "x", "retry_count": 0, "max_retries": 3,
                       "retry_delays_minutes": [], "last_retry_at": None, "next_retry_at": None,
                       "retry_reason": "NETWORK_UNAVAILABLE" if waiting_for_catch_up else None,
                       "waiting_for_network": waiting_for_catch_up,
                       "waiting_for_catch_up": waiting_for_catch_up,
                       "parent_execution_id": None, "root_execution_id": execution_id},
        "catch_up_info": {"catch_up_for_execution_ids": [], "catch_up_result": None,
                          "catch_up_completed_at": None},
    }


class CatchUpLinkageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        executions_dir = self.tmp / "executions"
        patchers = [
            mock.patch.object(jobs_config, "EXECUTIONS_DIR", executions_dir),
            mock.patch.object(execution_store, "EXECUTIONS_DIR", executions_dir),
        ]
        for p in patchers:
            p.start()
            self.addCleanup(p.stop)

    def test_no_pending_no_linkage(self):
        success = execution("s1", "2026-07-09T09:10:00+08:00", "SUCCESS")
        save_execution(success)
        result = apply_catch_up_linkage(success, "A_SHARE")
        self.assertEqual(result["catch_up_info"]["catch_up_for_execution_ids"], [])

    def test_single_pending_execution_linked(self):
        pending = execution("p1", "2026-07-09T08:00:00+08:00", "SKIPPED", waiting_for_catch_up=True)
        save_execution(pending)
        success = execution("s1", "2026-07-09T09:10:00+08:00", "SUCCESS")
        save_execution(success)
        result = apply_catch_up_linkage(success, "A_SHARE")
        self.assertEqual(result["catch_up_info"]["catch_up_for_execution_ids"], ["p1"])
        self.assertEqual(result["catch_up_info"]["catch_up_result"], "SUCCESS")
        self.assertIsNotNone(result["catch_up_info"]["catch_up_completed_at"])
        # 再次调用应产生一致的结果（持久化后可重复读取）
        from wir.scripts.jobs.execution_store import load_execution
        reloaded = load_execution("s1")
        self.assertEqual(reloaded["catch_up_info"]["catch_up_for_execution_ids"], ["p1"])

    def test_multiple_pending_all_linked(self):
        for eid, ts in [("p1", "08:00"), ("p2", "08:20"), ("p3", "08:40")]:
            save_execution(execution(eid, "2026-07-09T%s:00+08:00" % ts, "SKIPPED",
                                     waiting_for_catch_up=True))
        success = execution("s1", "2026-07-09T09:10:00+08:00", "SUCCESS")
        save_execution(success)
        result = apply_catch_up_linkage(success, "A_SHARE")
        self.assertEqual(set(result["catch_up_info"]["catch_up_for_execution_ids"]), {"p1", "p2", "p3"})

    def test_already_resolved_by_earlier_success_not_relinked(self):
        save_execution(execution("p1", "2026-07-09T08:00:00+08:00", "SKIPPED", waiting_for_catch_up=True))
        earlier_success = execution("s0", "2026-07-09T08:30:00+08:00", "SUCCESS")
        save_execution(earlier_success)
        apply_catch_up_linkage(earlier_success, "A_SHARE")
        # 现在再来一次新成功，不应重复认领已被 s0 解决的 p1
        new_success = execution("s1", "2026-07-09T09:10:00+08:00", "SUCCESS")
        save_execution(new_success)
        result = apply_catch_up_linkage(new_success, "A_SHARE")
        self.assertEqual(result["catch_up_info"]["catch_up_for_execution_ids"], [])

    def test_failed_execution_does_not_trigger_linkage(self):
        save_execution(execution("p1", "2026-07-09T08:00:00+08:00", "SKIPPED", waiting_for_catch_up=True))
        failed = execution("f1", "2026-07-09T09:10:00+08:00", "FAILED")
        save_execution(failed)
        result = apply_catch_up_linkage(failed, "A_SHARE")
        self.assertEqual(result["catch_up_info"]["catch_up_for_execution_ids"], [])

    def test_partial_success_also_resolves(self):
        save_execution(execution("p1", "2026-07-09T08:00:00+08:00", "SKIPPED", waiting_for_catch_up=True))
        partial = execution("ps1", "2026-07-09T09:10:00+08:00", "PARTIAL_SUCCESS")
        save_execution(partial)
        result = apply_catch_up_linkage(partial, "A_SHARE")
        self.assertEqual(result["catch_up_info"]["catch_up_for_execution_ids"], ["p1"])

    def test_module_isolation_us_equity_not_mixed_with_a_share(self):
        save_execution(execution("p1", "2026-07-09T08:00:00+08:00", "SKIPPED", waiting_for_catch_up=True,
                                 job="A_SHARE_DAILY_REFRESH"))
        us_success = execution("us1", "2026-07-09T09:10:00+08:00", "SUCCESS",
                               job="US_EQUITY_DAILY_REFRESH")
        save_execution(us_success)
        result = apply_catch_up_linkage(us_success, "US_EQUITY")
        self.assertEqual(result["catch_up_info"]["catch_up_for_execution_ids"], [])

    def test_no_recursion_does_not_scan_catch_up_triggered_by_catch_up(self):
        # apply_catch_up_linkage 只是一次性求值，不会再次调用自身或触发新的补偿检查
        save_execution(execution("p1", "2026-07-09T08:00:00+08:00", "SKIPPED", waiting_for_catch_up=True))
        success = execution("s1", "2026-07-09T09:10:00+08:00", "SUCCESS")
        success["trigger_type"] = "CATCH_UP"
        save_execution(success)
        result = apply_catch_up_linkage(success, "A_SHARE")
        # 应正常求值一次，不抛异常、不无限递归
        self.assertEqual(result["catch_up_info"]["catch_up_for_execution_ids"], ["p1"])


if __name__ == "__main__":
    unittest.main()
