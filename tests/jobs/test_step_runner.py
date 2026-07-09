import unittest

from wir.scripts.jobs.step_runner import run_step, skip_remaining


class StepRunnerTests(unittest.TestCase):
    def test_success_step(self):
        execution = {"steps": []}
        run_step(execution, "PRECHECK", lambda: {"message": "ok", "output_files": ["x"]})
        self.assertEqual(execution["steps"][0]["status"], "SUCCESS")
        self.assertEqual(execution["steps"][0]["output_files"], ["x"])

    def test_warning_step(self):
        execution = {"steps": []}
        run_step(execution, "PRECHECK", lambda: {"status": "WARNING", "warnings": ["late"]})
        self.assertEqual(execution["steps"][0]["status"], "WARNING")
        self.assertEqual(execution["steps"][0]["warnings"], ["late"])

    def test_failed_step_records_error(self):
        execution = {"steps": []}
        with self.assertRaises(RuntimeError):
            run_step(execution, "PRECHECK", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
        self.assertEqual(execution["steps"][0]["status"], "FAILED")
        self.assertEqual(execution["steps"][0]["error_code"], "RuntimeError")

    def test_skip_remaining(self):
        execution = {"steps": []}
        skip_remaining(execution, ["INDEX_FETCH"], "failed earlier")
        self.assertEqual(execution["steps"][0]["status"], "SKIPPED")


if __name__ == "__main__":
    unittest.main()

