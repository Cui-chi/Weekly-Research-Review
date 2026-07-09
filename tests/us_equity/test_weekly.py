from __future__ import annotations

import unittest
from datetime import datetime

from wir.scripts.us_equity.models import Observation, PriceBar
from wir.scripts.us_equity.time_utils import NY_TZ
from wir.scripts.us_equity.weekly import (
    generate_index_fact,
    generate_market_indicator_fact,
    generate_yield_fact,
)


FRESH = {"freshness_status": "FRESH"}


def bar(day, close):
    return PriceBar(date=day, open=close, high=close, low=close, close=close, volume=1.0,
                    source="yahoo:^NDX", source_authority="NON_OFFICIAL_MARKET_SOURCE",
                    fetched_at="t")


def obs(day, value, source="fred:DGS10"):
    return Observation(date=day, value=value, source=source,
                       source_authority="OFFICIAL_GOVERNMENT", fetched_at="t")


def ny(y, m, d, hh=21):
    return datetime(y, m, d, hh, 0, tzinfo=NY_TZ)


class IndexFactTests(unittest.TestCase):
    def test_weekly_return(self):
        bars = [bar("2026-07-02", 29500.0), bar("2026-07-06", 29697.87), bar("2026-07-08", 29252.56)]
        fact = generate_index_fact("NASDAQ100", bars, FRESH, "PASS", reference=ny(2026, 7, 8))
        self.assertEqual(fact["week_id"], "2026-W28")
        self.assertEqual(fact["current_week_last_trade_date"], "2026-07-08")
        self.assertEqual(fact["previous_week_last_trade_date"], "2026-07-02")
        self.assertAlmostEqual(fact["weekly_return"], 29252.56 / 29500.0 - 1)
        self.assertTrue(fact["partial_week"])
        self.assertEqual(fact["historical_validation_status"], "PASS")

    def test_missing_previous_week(self):
        bars = [bar("2026-07-06", 100.0), bar("2026-07-08", 101.0)]
        fact = generate_index_fact("SP500", bars, FRESH, "PASS", reference=ny(2026, 7, 8))
        self.assertIsNone(fact["weekly_return"])
        self.assertIsNone(fact["previous_week_close"])
        self.assertIn("weekly_return_unavailable_reason", fact)

    def test_holiday_week_uses_thursday(self):
        # 上周五休市（如耶稣受难日）：上周最后交易日为周四，本地计算自动使用
        bars = [bar("2026-07-02", 100.0), bar("2026-07-08", 103.0)]  # 07-03假日无bar
        fact = generate_index_fact("SP500", bars, FRESH, "PASS", reference=ny(2026, 7, 8))
        self.assertEqual(fact["previous_week_last_trade_date"], "2026-07-02")

    def test_full_week_not_partial(self):
        bars = [bar("2026-07-02", 100.0), bar("2026-07-10", 104.0)]
        fact = generate_index_fact("SP500", bars, FRESH, "PASS", reference=ny(2026, 7, 11, 0))
        self.assertFalse(fact["partial_week"])

    def test_no_bars_raises(self):
        with self.assertRaises(ValueError):
            generate_index_fact("SP500", [], FRESH, "PASS")


class YieldFactTests(unittest.TestCase):
    def test_basis_point_caliber(self):
        # 2.10% -> 2.25%：主口径必须是 +0.15pp / +15bp，不是 +7.14%
        observations = [obs("2026-07-02", 2.10), obs("2026-07-07", 2.25)]
        fact = generate_yield_fact("US10Y_NOMINAL_YIELD", observations, FRESH,
                                   reference=ny(2026, 7, 8))
        self.assertAlmostEqual(fact["weekly_change_percentage_points"], 0.15)
        self.assertAlmostEqual(fact["weekly_change_basis_points"], 15.0)
        self.assertNotIn("weekly_return", fact)

    def test_negative_real_yield_fact(self):
        observations = [obs("2026-07-02", -0.5, "fred:DFII10"), obs("2026-07-07", -0.4, "fred:DFII10")]
        fact = generate_yield_fact("US10Y_REAL_YIELD", observations, FRESH,
                                   reference=ny(2026, 7, 8))
        self.assertEqual(fact["latest_value_percent"], -0.4)
        self.assertAlmostEqual(fact["weekly_change_basis_points"], 10.0)

    def test_missing_previous_week_stays_null(self):
        observations = [obs("2026-07-07", 4.55)]
        fact = generate_yield_fact("US10Y_NOMINAL_YIELD", observations, FRESH,
                                   reference=ny(2026, 7, 8))
        self.assertIsNone(fact["weekly_change_percentage_points"])
        self.assertIsNone(fact["weekly_change_basis_points"])
        self.assertIn("weekly_change_unavailable_reason", fact)

    def test_lagged_observation_keeps_true_week(self):
        observations = [obs("2026-06-26", 4.40), obs("2026-07-02", 4.49)]
        fact = generate_yield_fact("US10Y_NOMINAL_YIELD", observations, FRESH,
                                   reference=ny(2026, 7, 8))
        self.assertEqual(fact["week_id"], "2026-W27")
        self.assertEqual(fact["latest_observation_date"], "2026-07-02")


class MarketIndicatorFactTests(unittest.TestCase):
    def test_vix_weekly_change_and_return(self):
        observations = [obs("2026-07-02", 15.81, "cboe:VIX"), obs("2026-07-08", 16.90, "cboe:VIX")]
        fact = generate_market_indicator_fact("VIX", observations, FRESH, reference=ny(2026, 7, 8))
        self.assertAlmostEqual(fact["weekly_change"], 1.09)
        self.assertAlmostEqual(fact["weekly_return"], 16.90 / 15.81 - 1)
        self.assertEqual(fact["caliber"], "CBOE_VIX_INDEX")

    def test_dollar_caliber_is_fed_broad_not_dxy(self):
        observations = [obs("2026-06-26", 120.89, "fred:DTWEXBGS"), obs("2026-07-02", 120.69, "fred:DTWEXBGS")]
        fact = generate_market_indicator_fact("DOLLAR_INDEX", observations, FRESH,
                                              reference=ny(2026, 7, 8))
        self.assertEqual(fact["caliber"], "FED_BROAD_NOMINAL_DOLLAR_INDEX")
        self.assertIn("非ICE美元指数DXY", fact["caliber_note"])
        self.assertNotIn("DXY", fact["name"])
        self.assertEqual(fact["name"], "美联储广义美元指数")

    def test_facts_contain_no_interpretation(self):
        observations = [obs("2026-07-02", 15.81, "cboe:VIX"), obs("2026-07-08", 36.90, "cboe:VIX")]
        fact = generate_market_indicator_fact("VIX", observations, FRESH, reference=ny(2026, 7, 8))
        text = str(fact)
        for banned in ("恐慌", "抄底", "风险已经释放"):
            self.assertNotIn(banned, text)


if __name__ == "__main__":
    unittest.main()
