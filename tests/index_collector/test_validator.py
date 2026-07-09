import unittest

from wir.scripts.index_collector.models import DailyBar
from wir.scripts.index_collector.validator import validate_against_backup


def bar(date, close, source="eastmoney"):
    return DailyBar(date, close, close + 1, close - 1, close, 100, 200, source, "now", "PASS")


class GenericValidatorTests(unittest.TestCase):
    def test_primary_only_status(self):
        result = validate_against_backup([bar("2026-07-08", 100)], [], primary_only=True)
        self.assertEqual(result["validation_status"], "PRIMARY_ONLY")

    def test_backup_unavailable_is_not_pass(self):
        result = validate_against_backup([bar("2026-07-08", 100)], [], primary_only=False)
        self.assertEqual(result["validation_status"], "UNAVAILABLE")

    def test_insufficient_common_dates_is_unavailable(self):
        result = validate_against_backup(
            [bar("2026-07-08", 100)],
            [bar("2026-07-08", 100, "yahoo")],
            primary_only=False,
        )
        self.assertEqual(result["validation_status"], "UNAVAILABLE")

    def test_twenty_common_dates_pass(self):
        primary = []
        backup = []
        for day in range(1, 21):
            date = "2026-06-%02d" % day
            primary.append(bar(date, 100 + day))
            backup.append(bar(date, 100 + day, "yahoo"))
        result = validate_against_backup(primary, backup)
        self.assertEqual(result["validation_status"], "PASS")
        self.assertEqual(result["common_dates_count"], 20)


if __name__ == "__main__":
    unittest.main()

