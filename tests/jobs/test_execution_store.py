import tempfile
import unittest
from pathlib import Path

from wir.scripts.jobs.execution_store import atomic_write_json
from wir.scripts.jobs.models import new_execution
from wir.scripts.jobs.status_rules import exit_code_for, status_from_steps
from wir.scripts.jobs.time_utils import duration_ms


class ExecutionStoreTests(unittest.TestCase):
    def test_atomic_write_json(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "record.json"
            atomic_write_json(path, {"status": "RUNNING"})
            self.assertIn("RUNNING", path.read_text())

    def test_new_execution_running(self):
        record = new_execution("id1", "A_SHARE_DAILY_REFRESH", "MANUAL", "/tmp")
        self.assertEqual(record["status"], "RUNNING")
        self.assertEqual(record["trigger_type"], "MANUAL")

    def test_duration_calculation(self):
        self.assertEqual(duration_ms("2026-07-08T10:00:00+08:00", "2026-07-08T10:00:01+08:00"), 1000)

    def test_exit_code_mapping(self):
        self.assertEqual(exit_code_for("SUCCESS"), 0)
        self.assertEqual(exit_code_for("FAILED"), 1)
        self.assertEqual(exit_code_for("PARTIAL_SUCCESS"), 2)
        self.assertEqual(exit_code_for("SKIPPED"), 3)

    def test_status_from_steps(self):
        self.assertEqual(status_from_steps([{"status": "SUCCESS"}]), "SUCCESS")
        self.assertEqual(status_from_steps([{"status": "WARNING"}]), "PARTIAL_SUCCESS")
        self.assertEqual(status_from_steps([{"status": "FAILED"}]), "FAILED")
        self.assertEqual(status_from_steps([{"status": "SKIPPED"}]), "SKIPPED")


if __name__ == "__main__":
    unittest.main()

