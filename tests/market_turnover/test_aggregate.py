from __future__ import annotations

import unittest

from wir.scripts.market_turnover.aggregate import combine_daily
from wir.scripts.market_turnover.models import MarketAmount
from wir.scripts.market_turnover.storage import merge_records
from tests.market_turnover.helpers import make_record, YI


def amt(market, date, value):
    return MarketAmount(market=market, date=date, amount_cny=value,
                        source="%s_official" % market, original_unit="亿元",
                        fetched_at="2026-07-08T09:00:00+08:00")


class AggregateTests(unittest.TestCase):
    def test_sse_plus_szse(self):
        recs = combine_daily([amt("sse", "2026-07-07", 100 * YI)], [amt("szse", "2026-07-07", 120 * YI)])
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0].total_a_share_amount_cny, 220 * YI)

    def test_one_market_missing_total_is_none(self):
        recs = combine_daily([amt("sse", "2026-07-07", 100 * YI)], [])
        self.assertEqual(recs[0].sse_stock_amount_cny, 100 * YI)
        self.assertIsNone(recs[0].szse_stock_amount_cny)
        self.assertIsNone(recs[0].total_a_share_amount_cny)

    def test_date_mismatch_produces_two_partial_days(self):
        recs = combine_daily([amt("sse", "2026-07-06", 100 * YI)], [amt("szse", "2026-07-07", 120 * YI)])
        by_date = {r.date: r for r in recs}
        self.assertIsNone(by_date["2026-07-06"].total_a_share_amount_cny)
        self.assertIsNone(by_date["2026-07-07"].total_a_share_amount_cny)

    def test_dates_sorted_ascending(self):
        recs = combine_daily(
            [amt("sse", "2026-07-07", 1 * YI), amt("sse", "2026-07-06", 1 * YI)],
            [amt("szse", "2026-07-07", 1 * YI), amt("szse", "2026-07-06", 1 * YI)],
        )
        self.assertEqual([r.date for r in recs], ["2026-07-06", "2026-07-07"])


class MergeTests(unittest.TestCase):
    def test_idempotent_update(self):
        existing = [make_record("2026-07-06", 100 * YI, 120 * YI)]
        incoming = [make_record("2026-07-06", 100 * YI, 120 * YI)]
        merged, stats = merge_records(existing, incoming)
        self.assertEqual(len(merged), 1)
        self.assertEqual(stats["added_records"], 0)
        self.assertEqual(stats["updated_records"], 0)
        self.assertEqual(stats["unchanged_records"], 1)

    def test_no_duplicate_dates_after_merge(self):
        existing = [make_record("2026-07-06", 100 * YI, 120 * YI)]
        incoming = [make_record("2026-07-06", 110 * YI, 120 * YI), make_record("2026-07-07", 90 * YI, 80 * YI)]
        merged, stats = merge_records(existing, incoming)
        dates = [r.date for r in merged]
        self.assertEqual(len(dates), len(set(dates)))
        self.assertEqual(stats["added_records"], 1)
        self.assertEqual(stats["updated_records"], 1)

    def test_update_changes_value(self):
        existing = [make_record("2026-07-06", 100 * YI, 120 * YI)]
        incoming = [make_record("2026-07-06", 130 * YI, 120 * YI)]
        merged, _ = merge_records(existing, incoming)
        self.assertEqual(merged[0].sse_stock_amount_cny, 130 * YI)


if __name__ == "__main__":
    unittest.main()
