import unittest

from wir.scripts.csi300.cross_source import validate_against_yahoo
from wir.scripts.csi300.models import DailyBar


def bar(date, close, source):
    return DailyBar(date, close, close + 1, close - 1, close, 100, 200 if source == "eastmoney" else None, source, "now")


class CrossSourceTests(unittest.TestCase):
    def test_exact_match(self):
        result = validate_against_yahoo([bar("2026-07-01", 100, "eastmoney")], [bar("2026-07-01", 100, "yahoo")])
        self.assertEqual(result["validation_status"], "PASS")

    def test_below_threshold(self):
        result = validate_against_yahoo([bar("2026-07-01", 100, "eastmoney")], [bar("2026-07-01", 100.04, "yahoo")])
        self.assertEqual(result["validation_status"], "PASS")

    def test_above_threshold(self):
        result = validate_against_yahoo([bar("2026-07-01", 100, "eastmoney")], [bar("2026-07-01", 100.2, "yahoo")])
        self.assertEqual(result["validation_status"], "FAIL")

    def test_yahoo_stale(self):
        primary = [bar("2026-07-01", 100, "eastmoney"), bar("2026-07-02", 101, "eastmoney")]
        yahoo = [bar("2026-07-01", 100, "yahoo")]
        result = validate_against_yahoo(primary, yahoo)
        self.assertEqual(result["validation_status"], "PASS_WITH_STALE_BACKUP")

    def test_yahoo_unavailable(self):
        result = validate_against_yahoo([bar("2026-07-01", 100, "eastmoney")], [])
        self.assertEqual(result["validation_status"], "UNAVAILABLE")


if __name__ == "__main__":
    unittest.main()

