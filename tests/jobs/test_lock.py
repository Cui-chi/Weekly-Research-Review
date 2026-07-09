import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from wir.scripts.jobs import lock


class LockTests(unittest.TestCase):
    def test_acquire_and_release(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            test_lock = Path(temp_dir) / "job.lock"
            with mock.patch.object(lock, "LOCK_FILE", test_lock):
                self.assertTrue(lock.acquire_lock("id1"))
                self.assertTrue(test_lock.exists())
                self.assertTrue(lock.release_lock("id1"))
                self.assertFalse(test_lock.exists())

    def test_busy_lock_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            test_lock = Path(temp_dir) / "job.lock"
            test_lock.write_text(json.dumps({"pid": 1, "execution_id": "other", "started_at": "2026-07-08T10:00:00+08:00"}))
            with mock.patch.object(lock, "LOCK_FILE", test_lock), mock.patch.object(lock, "_pid_alive", return_value=True):
                with self.assertRaises(lock.LockBusy):
                    lock.acquire_lock("id2")

    def test_stale_lock_cleaned(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            test_lock = Path(temp_dir) / "job.lock"
            test_lock.write_text(json.dumps({"pid": 999999, "execution_id": "old", "started_at": "2020-01-01T00:00:00+08:00"}))
            with mock.patch.object(lock, "LOCK_FILE", test_lock), mock.patch.object(lock, "_pid_alive", return_value=False):
                self.assertTrue(lock.acquire_lock("id2"))


if __name__ == "__main__":
    unittest.main()

