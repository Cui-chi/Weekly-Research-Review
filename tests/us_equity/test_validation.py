from __future__ import annotations

import unittest
from datetime import datetime

from wir.scripts.us_equity.models import Observation, PriceBar
from wir.scripts.us_equity.storage import merge_by_date
from wir.scripts.us_equity.time_utils import NY_TZ, last_complete_ny_trading_date
from wir.scripts.us_equity.validation import (
    cross_validate_index,
    evaluate_freshness,
    validate_series,
)


def bar(day, close=100.0, open_=99.0, high=101.0, low=98.0):
    return PriceBar(date=day, open=open_, high=high, low=low, close=close, volume=1.0,
                    source="yahoo:^NDX", source_authority="NON_OFFICIAL_MARKET_SOURCE",
                    fetched_at="t")


def obs(day, value):
    return Observation(date=day, value=value, source="fred:DFII10",
                       source_authority="OFFICIAL_GOVERNMENT", fetched_at="t")


def ny(y, m, d, hh=21):
    return datetime(y, m, d, hh, 0, tzinfo=NY_TZ)


class NyCalendarTests(unittest.TestCase):
    def test_after_close_is_same_day(self):
        self.assertEqual(last_complete_ny_trading_date(ny(2026, 7, 8, 21)).isoformat(), "2026-07-08")

    def test_before_close_is_previous_day(self):
        self.assertEqual(last_complete_ny_trading_date(ny(2026, 7, 8, 9)).isoformat(), "2026-07-07")

    def test_weekend_maps_to_friday(self):
        self.assertEqual(last_complete_ny_trading_date(ny(2026, 7, 11, 12)).isoformat(), "2026-07-10")

    def test_beijing_morning_is_ny_prior_evening(self):
        # 北京 07-09 09:30 = 纽约 07-08 21:30（夏令时），美股 07-08 已收盘完整
        beijing = datetime.fromisoformat("2026-07-09T09:30:00+08:00")
        self.assertEqual(last_complete_ny_trading_date(beijing).isoformat(), "2026-07-08")


class SeriesValidationTests(unittest.TestCase):
    def test_valid_price_series(self):
        result = validate_series([bar("2026-07-07"), bar("2026-07-08")], "NASDAQ100")
        self.assertEqual(result["errors"], [])

    def test_illegal_ohlc(self):
        broken = bar("2026-07-08", close=105.0, high=101.0)  # high < close
        result = validate_series([broken], "NASDAQ100")
        self.assertTrue(any("high < open/close" in msg for msg in result["errors"]))

    def test_duplicate_and_unordered_dates(self):
        result = validate_series([bar("2026-07-08"), bar("2026-07-08")], "NASDAQ100")
        self.assertTrue(any("duplicated" in msg for msg in result["errors"]))
        result = validate_series([bar("2026-07-08"), bar("2026-07-07")], "NASDAQ100")
        self.assertTrue(any("not ascending" in msg for msg in result["errors"]))

    def test_negative_real_yield_passes(self):
        result = validate_series([obs("2026-07-08", -1.08)], "US10Y_REAL_YIELD")
        self.assertEqual(result["errors"], [])

    def test_negative_vix_fails(self):
        record = Observation(date="2026-07-08", value=-1.0, source="cboe:VIX",
                             source_authority="OFFICIAL_EXCHANGE", fetched_at="t")
        result = validate_series([record], "VIX")
        self.assertTrue(any("value <= 0" in msg for msg in result["errors"]))

    def test_jump_only_warns(self):
        # 超出建议范围只告警，不报错、不修正
        result = validate_series([obs("2026-07-08", 18.0)], "US10Y_REAL_YIELD")
        self.assertEqual(result["errors"], [])
        self.assertTrue(result["warnings"])

    def test_latest_date_regression_rejected(self):
        result = validate_series([obs("2026-07-01", 2.0)], "US10Y_REAL_YIELD",
                                 previous_latest_date="2026-07-08")
        self.assertTrue(any("earlier than local latest" in msg for msg in result["errors"]))


class FreshnessTests(unittest.TestCase):
    def test_index_same_day_fresh(self):
        f = evaluate_freshness("2026-07-08", "NASDAQ100", reference=ny(2026, 7, 8, 21))
        self.assertEqual(f["freshness_status"], "FRESH")

    def test_index_one_gap_unknown_possible_holiday(self):
        f = evaluate_freshness("2026-07-07", "NASDAQ100", reference=ny(2026, 7, 8, 21))
        self.assertEqual(f["freshness_status"], "UNKNOWN")

    def test_index_two_gaps_stale(self):
        f = evaluate_freshness("2026-07-06", "NASDAQ100", reference=ny(2026, 7, 8, 21))
        self.assertEqual(f["freshness_status"], "STALE")

    def test_yield_t_plus_one_fresh(self):
        f = evaluate_freshness("2026-07-07", "US10Y_NOMINAL_YIELD", reference=ny(2026, 7, 8, 21))
        self.assertEqual(f["freshness_status"], "FRESH")

    def test_yield_two_lag_unknown_three_stale(self):
        self.assertEqual(evaluate_freshness("2026-07-06", "US10Y_NOMINAL_YIELD",
                                            reference=ny(2026, 7, 8, 21))["freshness_status"], "UNKNOWN")
        self.assertEqual(evaluate_freshness("2026-07-02", "US10Y_NOMINAL_YIELD",
                                            reference=ny(2026, 7, 8, 21))["freshness_status"], "STALE")

    def test_dollar_publication_window(self):
        # H.10 滞后按自然日窗口：12日内 FRESH，19日内 UNKNOWN，更久 STALE
        self.assertEqual(evaluate_freshness("2026-07-02", "DOLLAR_INDEX",
                                            reference=ny(2026, 7, 9))["freshness_status"], "FRESH")
        self.assertEqual(evaluate_freshness("2026-06-25", "DOLLAR_INDEX",
                                            reference=ny(2026, 7, 9))["freshness_status"], "UNKNOWN")
        self.assertEqual(evaluate_freshness("2026-06-10", "DOLLAR_INDEX",
                                            reference=ny(2026, 7, 9))["freshness_status"], "STALE")

    def test_no_observation_unknown(self):
        self.assertEqual(evaluate_freshness(None, "VIX")["freshness_status"], "UNKNOWN")


class CrossValidationTests(unittest.TestCase):
    def bars(self):
        return [bar("2026-07-0%d" % d, close=100.0 + d) for d in range(1, 9) if d != 4]

    def test_pass_when_matching(self):
        backup = {b.date: b.close for b in self.bars()}
        result = cross_validate_index(self.bars(), backup, reference=ny(2026, 7, 8, 21))
        self.assertEqual(result["status"], "PASS")

    def test_fail_on_mismatch(self):
        backup = {b.date: b.close * 1.02 for b in self.bars()}
        result = cross_validate_index(self.bars(), backup, reference=ny(2026, 7, 8, 21))
        self.assertEqual(result["status"], "FAIL")

    def test_backup_unavailable(self):
        result = cross_validate_index(self.bars(), None)
        self.assertEqual(result["status"], "UNAVAILABLE")

    def test_too_few_common_days_unavailable(self):
        backup = {"2026-07-08": 108.0}
        result = cross_validate_index(self.bars(), backup)
        self.assertEqual(result["status"], "UNAVAILABLE")

    def test_stale_backup(self):
        bars = [bar("2026-06-%02d" % d, close=100.0 + d) for d in range(22, 27)]
        bars += [bar("2026-07-0%d" % d, close=110.0 + d) for d in (1, 2, 3, 6, 7, 8)]
        backup = {b.date: b.close for b in bars if b.date <= "2026-07-03"}
        result = cross_validate_index(bars, backup, reference=ny(2026, 7, 8, 21))
        self.assertEqual(result["status"], "PASS_WITH_STALE_BACKUP")


class MergeTests(unittest.TestCase):
    def test_idempotent(self):
        existing = [obs("2026-07-07", 2.24)]
        merged, stats = merge_by_date(existing, [obs("2026-07-07", 2.24)])
        self.assertEqual(stats, {"added_records": 0, "updated_records": 0, "unchanged_records": 1})
        self.assertEqual(len(merged), 1)

    def test_extend_and_update(self):
        existing = [obs("2026-07-07", 2.24)]
        merged, stats = merge_by_date(existing, [obs("2026-07-07", 2.25), obs("2026-07-08", 2.30)])
        self.assertEqual(stats["added_records"], 1)
        self.assertEqual(stats["updated_records"], 1)
        self.assertEqual([m.date for m in merged], ["2026-07-07", "2026-07-08"])

    def test_windowed_fetch_keeps_older_history(self):
        existing = [obs("2026-01-05", 2.0), obs("2026-07-07", 2.24)]
        merged, _ = merge_by_date(existing, [obs("2026-07-08", 2.30)])
        self.assertEqual(len(merged), 3)
        self.assertEqual(merged[0].date, "2026-01-05")


if __name__ == "__main__":
    unittest.main()
