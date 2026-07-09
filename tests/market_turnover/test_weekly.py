from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta

from wir.scripts.market_turnover.time_utils import SHANGHAI_TZ, iso_year_week
from wir.scripts.market_turnover.weekly import generate_weekly_fact
from tests.market_turnover.helpers import make_record, YI


FRESH = {"freshness_status": "FRESH"}


def dt(y, m, d, hh=9, mm=0):
    return datetime(y, m, d, hh, mm, tzinfo=SHANGHAI_TZ)


def business_days_back(end, n):
    days = []
    cur = end
    while len(days) < n:
        if cur.weekday() < 5:
            days.append(cur)
        cur -= timedelta(days=1)
    return list(reversed(days))


def rec_for(d, sse, szse):
    return make_record(d.strftime("%Y-%m-%d"), sse, szse)


class WeeklyTests(unittest.TestCase):
    def test_full_week(self):
        cur = [rec_for(date(2026, 7, d), 100 * YI, 100 * YI) for d in (6, 7, 8, 9, 10)]
        prev = [rec_for(date(2026, 6, 29), 80 * YI, 80 * YI),
                rec_for(date(2026, 6, 30), 80 * YI, 80 * YI),
                rec_for(date(2026, 7, 1), 80 * YI, 80 * YI),
                rec_for(date(2026, 7, 2), 80 * YI, 80 * YI),
                rec_for(date(2026, 7, 3), 80 * YI, 80 * YI)]
        weekly = generate_weekly_fact(prev + cur, FRESH, "PRIMARY_ONLY", checked_dt=dt(2026, 7, 11))
        self.assertEqual(weekly["current_week_trade_days"], 5)
        self.assertEqual(weekly["previous_week_trade_days"], 5)
        self.assertEqual(weekly["current_week_avg_amount_cny"], 200 * YI)
        self.assertEqual(weekly["previous_week_avg_amount_cny"], 160 * YI)
        self.assertAlmostEqual(weekly["wow_change"], 200 / 160 - 1)
        self.assertFalse(weekly["partial_week"])
        self.assertEqual(weekly["week_id"], "%04d-W%02d" % iso_year_week(date(2026, 7, 10)))

    def test_partial_week(self):
        cur = [rec_for(date(2026, 7, d), 100 * YI, 100 * YI) for d in (6, 7, 8)]
        prev = [rec_for(date(2026, 7, d), 80 * YI, 80 * YI) for d in (1, 2, 3)]
        weekly = generate_weekly_fact(prev + cur, FRESH, "PRIMARY_ONLY", checked_dt=dt(2026, 7, 8, 14, 0))
        self.assertTrue(weekly["partial_week"])
        self.assertEqual(weekly["current_week_trade_days"], 3)
        self.assertEqual(weekly["current_week_avg_amount_cny"], 200 * YI)

    def test_holiday_week_not_divided_by_five(self):
        # Only 4 trading days in the current week (Monday is a holiday).
        cur = [rec_for(date(2026, 7, d), 100 * YI, 100 * YI) for d in (7, 8, 9, 10)]
        prev = [rec_for(date(2026, 7, d), 100 * YI, 100 * YI) for d in (1, 2, 3)]
        weekly = generate_weekly_fact(prev + cur, FRESH, "PRIMARY_ONLY", checked_dt=dt(2026, 7, 11))
        self.assertEqual(weekly["current_week_trade_days"], 4)
        # Average uses trading-day count (4), never a fixed 5.
        self.assertEqual(weekly["current_week_avg_amount_cny"], 200 * YI)

    def test_prev_and_current_week_different_counts(self):
        cur = [rec_for(date(2026, 7, d), 100 * YI, 100 * YI) for d in (6, 7, 8, 9, 10)]
        prev = [rec_for(date(2026, 7, d), 90 * YI, 90 * YI) for d in (1, 2, 3)]  # only 3 days
        weekly = generate_weekly_fact(prev + cur, FRESH, "PRIMARY_ONLY", checked_dt=dt(2026, 7, 11))
        self.assertEqual(weekly["previous_week_trade_days"], 3)
        self.assertEqual(weekly["previous_week_avg_amount_cny"], 180 * YI)
        self.assertAlmostEqual(weekly["wow_change"], 200 / 180 - 1)

    def test_missing_previous_week(self):
        cur = [rec_for(date(2026, 7, d), 100 * YI, 100 * YI) for d in (6, 7, 8, 9, 10)]
        weekly = generate_weekly_fact(cur, FRESH, "PRIMARY_ONLY", checked_dt=dt(2026, 7, 11))
        self.assertEqual(weekly["previous_week_trade_days"], 0)
        self.assertIsNone(weekly["previous_week_avg_amount_cny"])
        self.assertIsNone(weekly["wow_change"])

    def test_rolling_insufficient(self):
        cur = [rec_for(date(2026, 7, d), 100 * YI, 100 * YI) for d in (6, 7, 8, 9, 10)]
        prev = [rec_for(date(2026, 7, d), 100 * YI, 100 * YI) for d in (1, 2, 3)]
        weekly = generate_weekly_fact(prev + cur, FRESH, "PRIMARY_ONLY", checked_dt=dt(2026, 7, 11))
        self.assertIsNone(weekly["rolling_20d_avg_amount_cny"])
        self.assertIsNone(weekly["vs_20d_avg"])

    def test_rolling_sufficient(self):
        days = business_days_back(date(2026, 7, 10), 25)
        records = [rec_for(d, 100 * YI, 100 * YI) for d in days]
        weekly = generate_weekly_fact(records, FRESH, "PRIMARY_ONLY", checked_dt=dt(2026, 7, 11))
        self.assertEqual(weekly["rolling_20d_avg_amount_cny"], 200 * YI)
        self.assertAlmostEqual(weekly["vs_20d_avg"], 0.0)

    def test_cross_year_week(self):
        # Current ISO week early Jan 2026, previous week straddles the year boundary.
        cur = [rec_for(date(2026, 1, d), 100 * YI, 100 * YI) for d in (5, 6, 7, 8, 9)]
        prev = [rec_for(date(2025, 12, 29), 90 * YI, 90 * YI),
                rec_for(date(2025, 12, 30), 90 * YI, 90 * YI),
                rec_for(date(2025, 12, 31), 90 * YI, 90 * YI),
                rec_for(date(2026, 1, 2), 90 * YI, 90 * YI)]
        weekly = generate_weekly_fact(prev + cur, FRESH, "PRIMARY_ONLY", checked_dt=dt(2026, 1, 10))
        self.assertGreater(weekly["previous_week_trade_days"], 0)
        self.assertIsNotNone(weekly["wow_change"])


if __name__ == "__main__":
    unittest.main()
