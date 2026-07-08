import unittest

from wir.scripts.csi300.models import DailyBar
from wir.scripts.csi300.weekly import generate_weekly_fact


def bar(date, close):
    return DailyBar(date, close, close + 1, close - 1, close, 100, 200, "eastmoney", "now", "PASS")


def freshness(checked_at="2026-07-08T12:00:00+08:00"):
    return {"freshness_status": "FRESH", "checked_at": checked_at}


def cross(status="PASS"):
    return {"validation_status": status}


class WeeklyTests(unittest.TestCase):
    def test_normal_complete_week(self):
        fact = generate_weekly_fact(
            [bar("2026-06-26", 100), bar("2026-07-03", 110)],
            freshness("2026-07-04T12:00:00+08:00"),
            cross(),
        )
        self.assertAlmostEqual(fact["weekly_return"], 0.1)
        self.assertFalse(fact["partial_week"])

    def test_holiday_missing_friday_uses_actual_last_trade_day(self):
        fact = generate_weekly_fact(
            [bar("2026-06-26", 100), bar("2026-07-02", 105)],
            freshness("2026-07-04T12:00:00+08:00"),
            cross(),
        )
        self.assertEqual(fact["current_week_last_trade_date"], "2026-07-02")

    def test_partial_week(self):
        fact = generate_weekly_fact(
            [bar("2026-07-03", 100), bar("2026-07-07", 99)],
            freshness("2026-07-08T12:00:00+08:00"),
            cross(),
        )
        self.assertTrue(fact["partial_week"])

    def test_missing_previous_week_fails(self):
        with self.assertRaises(ValueError):
            generate_weekly_fact([bar("2026-07-07", 99)], freshness(), cross())

    def test_cross_year_week(self):
        fact = generate_weekly_fact(
            [bar("2025-12-26", 100), bar("2026-01-02", 110)],
            freshness("2026-01-03T12:00:00+08:00"),
            cross(),
        )
        self.assertEqual(fact["previous_week_last_trade_date"], "2025-12-26")


if __name__ == "__main__":
    unittest.main()

