from __future__ import annotations

import unittest
from datetime import datetime

from wir.scripts.market_turnover.time_utils import SHANGHAI_TZ
from wir.scripts.market_turnover.validation import (
    check_magnitude,
    derive_validation_status,
    evaluate_freshness,
    validate_record,
    validate_series,
)
from tests.market_turnover.helpers import make_record, YI


def at(y, m, d, hh=17, mm=0):
    return datetime(y, m, d, hh, mm, tzinfo=SHANGHAI_TZ)


class SingleDayTests(unittest.TestCase):
    def test_valid_record(self):
        self.assertEqual(validate_record(make_record("2026-07-07", 100 * YI, 120 * YI)), [])

    def test_negative_market(self):
        self.assertIn("sse_stock_amount_cny <= 0",
                      validate_record(make_record("2026-07-07", -1, 120 * YI, total=None)))

    def test_missing_market(self):
        errs = validate_record(make_record("2026-07-07", None, 120 * YI))
        self.assertTrue(any("sse_stock_amount_cny is missing" in e for e in errs))

    def test_total_mismatch(self):
        rec = make_record("2026-07-07", 100 * YI, 120 * YI, total=999 * YI)
        self.assertIn("total != sse + szse", validate_record(rec))

    def test_empty_date(self):
        self.assertIn("date is empty", validate_record(make_record("", 100 * YI, 120 * YI)))


class MagnitudeTests(unittest.TestCase):
    def test_below_min_warns(self):
        # 5亿元 < 10亿元 lower bound
        warns = check_magnitude(make_record("2026-07-07", 5 * 1e8, 120 * YI))
        self.assertTrue(any("possible unit error" in w for w in warns))

    def test_above_max_warns(self):
        warns = check_magnitude(make_record("2026-07-07", 11_000_000_000_000, 120 * YI))
        self.assertTrue(any("possible unit error" in w for w in warns))

    def test_normal_no_warn(self):
        self.assertEqual(check_magnitude(make_record("2026-07-07", 100 * YI, 120 * YI)), [])


class SequenceTests(unittest.TestCase):
    def test_duplicate_dates(self):
        recs = [make_record("2026-07-07", 1 * YI, 1 * YI), make_record("2026-07-07", 1 * YI, 1 * YI)]
        self.assertIn("date is duplicated", validate_series(recs)["errors"])

    def test_non_ascending(self):
        recs = [make_record("2026-07-08", 1 * YI, 1 * YI), make_record("2026-07-07", 1 * YI, 1 * YI)]
        self.assertIn("date is not strictly ascending", validate_series(recs)["errors"])

    def test_latest_cannot_go_backward(self):
        recs = [make_record("2026-07-06", 1 * YI, 1 * YI)]
        result = validate_series(recs, previous_latest_date="2026-07-07")
        self.assertIn("latest fetched date is earlier than local latest date", result["errors"])

    def test_extreme_jump_is_warning_only(self):
        recs = [make_record("2026-07-06", 100 * YI, 100 * YI), make_record("2026-07-07", 10 * YI, 10 * YI)]
        result = validate_series(recs)
        self.assertEqual(result["errors"], [])
        self.assertTrue(any("jump" in w for w in result["warnings"]))


class FreshnessTests(unittest.TestCase):
    def test_fresh_today(self):
        recs = [make_record("2026-07-07", 1 * YI, 1 * YI)]
        f = evaluate_freshness(recs, checked_at=at(2026, 7, 7, 17))
        self.assertEqual(f["freshness_status"], "FRESH")

    def test_stale_when_old(self):
        recs = [make_record("2026-07-01", 1 * YI, 1 * YI)]
        f = evaluate_freshness(recs, checked_at=at(2026, 7, 7, 17))
        self.assertEqual(f["freshness_status"], "STALE")

    def test_unknown_without_records(self):
        f = evaluate_freshness([], checked_at=at(2026, 7, 7, 17))
        self.assertEqual(f["freshness_status"], "UNKNOWN")


class ValidationStatusTests(unittest.TestCase):
    def test_primary_only_when_valid_and_no_backup(self):
        recs = [make_record("2026-07-07", 100 * YI, 120 * YI)]
        self.assertEqual(derive_validation_status(recs, backup_available=False), "PRIMARY_ONLY")

    def test_unavailable_without_records(self):
        self.assertEqual(derive_validation_status([]), "UNAVAILABLE")

    def test_fail_when_all_invalid(self):
        recs = [make_record("2026-07-07", None, None, total=None)]
        self.assertEqual(derive_validation_status(recs), "FAIL")

    def test_pass_with_backup(self):
        recs = [make_record("2026-07-07", 100 * YI, 120 * YI)]
        self.assertEqual(derive_validation_status(recs, backup_available=True), "PASS")

    def test_pass_with_stale_backup(self):
        recs = [make_record("2026-07-07", 100 * YI, 120 * YI)]
        self.assertEqual(
            derive_validation_status(recs, backup_available=True, backup_stale=True),
            "PASS_WITH_STALE_BACKUP",
        )


if __name__ == "__main__":
    unittest.main()
