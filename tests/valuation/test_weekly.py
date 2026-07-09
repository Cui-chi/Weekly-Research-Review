from __future__ import annotations

import unittest
from datetime import datetime

from wir.scripts.valuation.models import ValuationBar
from wir.scripts.valuation.time_utils import SHANGHAI_TZ
from wir.scripts.valuation.weekly import generate_weekly_fact


FRESH = {"freshness_status": "FRESH"}


def bar(date, pe=14.0, pb=None):
    return ValuationBar(date=date, pe_ttm=pe, pb=pb, source="csindex_official",
                        source_authority="OFFICIAL_INDEX_PROVIDER",
                        fetched_at="2026-07-08T15:00:00+08:00")


def dt(y, m, d, hh=15):
    return datetime(y, m, d, hh, 0, tzinfo=SHANGHAI_TZ)


class WeeklyValuationTests(unittest.TestCase):
    def test_normal_current_week(self):
        bars = [bar("2026-07-02", 14.5, 1.45), bar("2026-07-03", 14.53, 1.44),
                bar("2026-07-06", 14.6, 1.43), bar("2026-07-07", 14.45, 1.42)]
        fact = generate_weekly_fact("CSI300", bars, FRESH, "PRIMARY_ONLY", checked_dt=dt(2026, 7, 8))
        self.assertEqual(fact["indicator"], "CSI300_VALUATION")
        self.assertEqual(fact["pe_ttm"], 14.45)
        self.assertEqual(fact["previous_week_pe_ttm"], 14.53)
        self.assertAlmostEqual(fact["pe_weekly_change"], 14.45 / 14.53 - 1)
        self.assertEqual(fact["pb"], 1.42)
        self.assertEqual(fact["previous_week_pb"], 1.44)
        self.assertEqual(fact["pb_status"], "OK")
        self.assertTrue(fact["partial_week"])
        self.assertEqual(fact["week_id"], "2026-W28")

    def test_missing_previous_week(self):
        bars = [bar("2026-07-06"), bar("2026-07-07")]
        fact = generate_weekly_fact("CSI300", bars, FRESH, "PRIMARY_ONLY", checked_dt=dt(2026, 7, 8))
        self.assertIsNone(fact["previous_week_pe_ttm"])
        self.assertIsNone(fact["pe_weekly_change"])  # never substituted

    def test_pb_no_history(self):
        bars = [bar("2026-07-03", 14.5, None), bar("2026-07-07", 14.45, 1.42)]
        fact = generate_weekly_fact("CSI300", bars, FRESH, "PRIMARY_ONLY", checked_dt=dt(2026, 7, 8))
        self.assertEqual(fact["pb"], 1.42)
        self.assertIsNone(fact["pb_weekly_change"])
        self.assertEqual(fact["pb_status"], "NO_HISTORY")

    def test_a500_pb_not_available(self):
        bars = [bar("2026-07-03", 16.8), bar("2026-07-07", 16.67)]
        fact = generate_weekly_fact("CSI_A500", bars, FRESH, "PRIMARY_ONLY", checked_dt=dt(2026, 7, 8))
        self.assertIsNone(fact["pb"])
        self.assertEqual(fact["pb_status"], "NOT_AVAILABLE")
        self.assertEqual(fact["indicator"], "CSI_A500_VALUATION")

    def test_valuation_date_lags_price_date(self):
        # Only Monday's valuation is published while prices exist through Tuesday:
        # the fact must anchor to the latest VALUATION observation, not invent one.
        bars = [bar("2026-07-03", 14.5, 1.44), bar("2026-07-06", 14.6, 1.43)]
        fact = generate_weekly_fact("CSI300", bars, FRESH, "PRIMARY_ONLY", checked_dt=dt(2026, 7, 8))
        self.assertEqual(fact["latest_observation_date"], "2026-07-06")
        self.assertEqual(fact["pe_ttm"], 14.6)

    def test_full_week_not_partial(self):
        bars = [bar("2026-07-03", 14.5, 1.44), bar("2026-07-07", 14.45, 1.42)]
        fact = generate_weekly_fact("CSI300", bars, FRESH, "PRIMARY_ONLY", checked_dt=dt(2026, 7, 11))
        self.assertFalse(fact["partial_week"])

    def test_no_valid_observations_raises(self):
        with self.assertRaises(ValueError):
            generate_weekly_fact("CSI300", [bar("2026-07-07", None)], FRESH, "PRIMARY_ONLY",
                                 checked_dt=dt(2026, 7, 8))

    def test_field_name_reflects_ttm_caliber(self):
        bars = [bar("2026-07-07", 14.45, 1.42)]
        fact = generate_weekly_fact("CSI300", bars, FRESH, "PRIMARY_ONLY", checked_dt=dt(2026, 7, 8))
        # The fact must expose the TTM caliber under pe_ttm and never a bare/ambiguous pe.
        self.assertIn("pe_ttm", fact)
        self.assertNotIn("pe", fact)
        self.assertNotIn("pe_static", fact)


if __name__ == "__main__":
    unittest.main()
