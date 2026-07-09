from __future__ import annotations

import unittest
from datetime import datetime

from wir.scripts.valuation.models import ValuationBar
from wir.scripts.valuation.storage import merge_bars
from wir.scripts.valuation.time_utils import SHANGHAI_TZ
from wir.scripts.valuation.validation import (
    check_ranges,
    derive_validation_status,
    evaluate_freshness,
    validate_bar,
    validate_series,
)


def bar(date="2026-07-07", pe=14.45, pb=1.42, status="PASS"):
    return ValuationBar(date=date, pe_ttm=pe, pb=pb, source="csindex_official",
                        source_authority="OFFICIAL_INDEX_PROVIDER",
                        fetched_at="2026-07-08T15:00:00+08:00", validation_status=status)


def at(y, m, d, hh=17):
    return datetime(y, m, d, hh, 0, tzinfo=SHANGHAI_TZ)


class BarValidationTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate_bar(bar()), [])

    def test_illegal_pe(self):
        self.assertIn("pe_ttm <= 0", validate_bar(bar(pe=-1)))
        self.assertIn("pe_ttm is missing", validate_bar(bar(pe=None)))

    def test_illegal_pb(self):
        self.assertIn("pb <= 0", validate_bar(bar(pb=-0.5)))

    def test_pb_nullable_by_design(self):
        # A500 has no PB source: None is allowed (not connected), never coerced to 0.
        self.assertEqual(validate_bar(bar(pb=None)), [])
        self.assertIn("pb is missing", validate_bar(bar(pb=None), pb_required=True))

    def test_empty_date(self):
        self.assertIn("date is empty", validate_bar(bar(date="")))


class RangeWarningTests(unittest.TestCase):
    def test_pe_out_of_range_warns(self):
        self.assertTrue(check_ranges(bar(pe=250.0)))
        self.assertTrue(check_ranges(bar(pe=2.0)))

    def test_pb_out_of_range_warns(self):
        self.assertTrue(check_ranges(bar(pb=0.05)))
        self.assertTrue(check_ranges(bar(pb=45.0)))

    def test_normal_no_warning(self):
        self.assertEqual(check_ranges(bar()), [])


class SeriesTests(unittest.TestCase):
    def test_duplicate_dates(self):
        result = validate_series([bar(), bar()])
        self.assertIn("date is duplicated", result["errors"])

    def test_latest_cannot_regress(self):
        result = validate_series([bar(date="2026-07-01")], previous_latest_date="2026-07-07")
        self.assertIn("latest fetched date is earlier than local latest date", result["errors"])


class FreshnessTests(unittest.TestCase):
    def test_same_day_fresh(self):
        f = evaluate_freshness([bar(date="2026-07-07")], checked_at=at(2026, 7, 7))
        self.assertEqual(f["freshness_status"], "FRESH")

    def test_one_day_publication_lag_fresh(self):
        # Valuation publishes with lag: T-1 observation on a Wednesday is FRESH.
        f = evaluate_freshness([bar(date="2026-07-07")], checked_at=at(2026, 7, 8))
        self.assertEqual(f["freshness_status"], "FRESH")

    def test_two_weekdays_unknown(self):
        f = evaluate_freshness([bar(date="2026-07-06")], checked_at=at(2026, 7, 8))
        self.assertEqual(f["freshness_status"], "UNKNOWN")

    def test_stale(self):
        f = evaluate_freshness([bar(date="2026-06-30")], checked_at=at(2026, 7, 8))
        self.assertEqual(f["freshness_status"], "STALE")

    def test_no_records_unknown(self):
        f = evaluate_freshness([], checked_at=at(2026, 7, 8))
        self.assertEqual(f["freshness_status"], "UNKNOWN")


class StatusTests(unittest.TestCase):
    def test_primary_only_when_valid(self):
        self.assertEqual(derive_validation_status([bar()]), "PRIMARY_ONLY")

    def test_unavailable_and_fail(self):
        self.assertEqual(derive_validation_status([]), "UNAVAILABLE")
        self.assertEqual(derive_validation_status([bar(pe=None)]), "FAIL")


class MergeTests(unittest.TestCase):
    def test_pe_refetch_does_not_erase_pb(self):
        existing = [bar()]
        refetch = [ValuationBar(date="2026-07-07", pe_ttm=14.50, pb=None,
                                source="csindex_official", source_authority="OFFICIAL_INDEX_PROVIDER",
                                fetched_at="later")]
        merged, stats = merge_bars(existing, refetch)
        self.assertEqual(merged[0].pe_ttm, 14.50)
        self.assertEqual(merged[0].pb, 1.42)  # preserved
        self.assertEqual(stats["updated_records"], 1)

    def test_idempotent(self):
        existing = [bar()]
        merged, stats = merge_bars(existing, [bar()])
        self.assertEqual(stats["unchanged_records"], 1)
        self.assertEqual(stats["added_records"], 0)


if __name__ == "__main__":
    unittest.main()
