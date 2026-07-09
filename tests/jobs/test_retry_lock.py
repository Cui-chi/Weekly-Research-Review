from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from wir.scripts.jobs import lock


class RootExecutionIdLockTests(unittest.TestCase):
    def test_root_execution_id_recorded_in_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock_file = Path(tmp) / "job.lock"
            lock.acquire_lock("attempt-2", lock_file=lock_file, root_execution_id="attempt-1")
            payload = json.loads(lock_file.read_text())
            self.assertEqual(payload["execution_id"], "attempt-2")
            self.assertEqual(payload["root_execution_id"], "attempt-1")

    def test_root_execution_id_defaults_to_execution_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock_file = Path(tmp) / "job.lock"
            lock.acquire_lock("solo", lock_file=lock_file)
            payload = json.loads(lock_file.read_text())
            self.assertEqual(payload["root_execution_id"], "solo")

    def test_lock_released_between_retry_attempts(self):
        # 重试编排器在两次尝试之间释放锁（不覆盖整个重试周期）：另一个模块内的
        # MANUAL 调用应能在等待窗口内正常获取同一把锁。
        with tempfile.TemporaryDirectory() as tmp:
            lock_file = Path(tmp) / "job.lock"
            lock.acquire_lock("attempt-1", lock_file=lock_file, root_execution_id="attempt-1")
            lock.release_lock("attempt-1", lock_file=lock_file)
            self.assertFalse(lock_file.exists())
            # 现在应该可以被新的调用立即获取，不抛 LockBusy
            self.assertTrue(lock.acquire_lock("manual-1", lock_file=lock_file))

    def test_a_share_and_us_equity_locks_are_independent_files(self):
        from wir.scripts.jobs.config import lock_file_for
        self.assertNotEqual(lock_file_for("A_SHARE"), lock_file_for("US_EQUITY"))

    def test_concurrent_modules_do_not_block_each_other(self):
        with tempfile.TemporaryDirectory() as tmp:
            a_lock = Path(tmp) / "a.lock"
            us_lock = Path(tmp) / "us.lock"
            self.assertTrue(lock.acquire_lock("a-exec", lock_file=a_lock))
            self.assertTrue(lock.acquire_lock("us-exec", lock_file=us_lock))  # 不受A股锁影响
            self.assertTrue(lock.release_lock("a-exec", lock_file=a_lock))
            self.assertTrue(lock.release_lock("us-exec", lock_file=us_lock))

    def test_stale_lock_cleaned_even_with_root_execution_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock_file = Path(tmp) / "job.lock"
            lock_file.write_text(json.dumps({
                "pid": 999999, "execution_id": "old", "root_execution_id": "old-root",
                "started_at": "2020-01-01T00:00:00+08:00",
            }))
            with mock.patch.object(lock, "_pid_alive", return_value=False):
                self.assertTrue(lock.acquire_lock("new", lock_file=lock_file, root_execution_id="new-root"))
            payload = json.loads(lock_file.read_text())
            self.assertEqual(payload["root_execution_id"], "new-root")


if __name__ == "__main__":
    unittest.main()
