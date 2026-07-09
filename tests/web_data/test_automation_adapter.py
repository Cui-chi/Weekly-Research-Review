import unittest
from unittest import mock

from wir.web.data_adapter import builder


class AutomationAdapterTests(unittest.TestCase):
    def test_no_task_records(self):
        with mock.patch.object(builder, "LATEST_JSON") as latest_path, \
             mock.patch.object(builder, "list_executions", return_value=[]):
            latest_path.exists.return_value = False
            data = builder._load_automation()
        self.assertEqual(data["recent_executions"], [])

    def test_recent_twenty_sorted_by_store(self):
        records = [{"execution_id": str(i), "steps": [], "data_result": {}} for i in range(25)]
        with mock.patch.object(builder, "LATEST_JSON") as latest_path, \
             mock.patch.object(builder, "list_executions", return_value=records[:20]):
            latest_path.exists.return_value = False
            data = builder._load_automation()
        self.assertEqual(len(data["recent_executions"]), 20)

    def test_failed_latest_with_success_reference(self):
        latest = {
            "latest_execution_id": "bad",
            "latest_status": "FAILED",
            "latest_successful_execution_id": "ok",
        }
        records = [{"execution_id": "ok", "status": "SUCCESS", "steps": [], "data_result": {}}]
        with mock.patch.object(builder, "LATEST_JSON") as latest_path, \
             mock.patch.object(builder, "safe_load_json", return_value=latest), \
             mock.patch.object(builder, "list_executions", return_value=records):
            latest_path.exists.return_value = True
            data = builder._load_automation()
        self.assertEqual(data["latest"]["latest_status"], "FAILED")
        self.assertEqual(data["latest_success"]["execution_id"], "ok")


if __name__ == "__main__":
    unittest.main()

