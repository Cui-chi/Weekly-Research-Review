import unittest

from wir.scripts.index_collector.config import get_index_config
from wir.scripts.index_collector.models import DailyBar
from wir.scripts.index_collector.weekly_return import generate_weekly_fact


def bar(date, close):
    return DailyBar(date, close, close + 1, close - 1, close, 100, 200, "eastmoney", "now", "PASS")


class GenericWeeklyReturnTests(unittest.TestCase):
    def test_weekly_fact_contains_config_metadata(self):
        config = get_index_config("CSI_A500")
        fact = generate_weekly_fact(
            config,
            [bar("2026-07-03", 100), bar("2026-07-08", 101)],
            {"freshness_status": "FRESH", "checked_at": "2026-07-08T12:00:00+08:00"},
            {"validation_status": "PRIMARY_ONLY"},
        )
        self.assertEqual(fact["indicator"], "CSI_A500")
        self.assertEqual(fact["name"], "中证A500")
        self.assertIsNone(fact["historical_validation_source"])
        self.assertEqual(fact["historical_validation_status"], "PRIMARY_ONLY")


if __name__ == "__main__":
    unittest.main()

