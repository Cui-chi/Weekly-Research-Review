import unittest
from unittest import mock

from wir.scripts.jobs.catch_up import needs_catch_up


class CatchUpTests(unittest.TestCase):
    def test_no_previous_success_needs_catch_up(self):
        with mock.patch("wir.scripts.jobs.catch_up.latest_successful_execution", return_value=None):
            needed, _ = needs_catch_up()
        self.assertTrue(needed)

    def test_no_gap(self):
        previous = {"data_result": {"latest_trade_date": "2026-07-07"}}
        with mock.patch("wir.scripts.jobs.catch_up.latest_successful_execution", return_value=previous), \
             mock.patch("wir.scripts.jobs.catch_up.extract_data_result", return_value={"latest_trade_date": "2026-07-07"}):
            needed, _ = needs_catch_up()
        self.assertFalse(needed)

    def test_gap_detected(self):
        previous = {"data_result": {"latest_trade_date": "2026-07-06"}}
        with mock.patch("wir.scripts.jobs.catch_up.latest_successful_execution", return_value=previous), \
             mock.patch("wir.scripts.jobs.catch_up.extract_data_result", return_value={"latest_trade_date": "2026-07-07"}):
            needed, _ = needs_catch_up()
        self.assertTrue(needed)


if __name__ == "__main__":
    unittest.main()

