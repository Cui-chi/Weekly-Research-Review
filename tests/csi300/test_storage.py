import tempfile
import unittest
from pathlib import Path

from wir.scripts.csi300.models import DailyBar
from wir.scripts.csi300.storage import merge_bars, read_daily_csv, write_daily_csv


def bar(date, close):
    return DailyBar(
        date=date,
        open=close - 1,
        high=close + 1,
        low=close - 2,
        close=close,
        volume=100,
        amount=200,
        source="eastmoney",
        fetched_at="now",
        validation_status="PASS",
    )


class StorageTests(unittest.TestCase):
    def test_initial_write(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "daily.csv"
            write_daily_csv([bar("2026-07-01", 10)], path)
            self.assertEqual(len(read_daily_csv(path)), 1)

    def test_fill_new_date(self):
        merged, stats = merge_bars([bar("2026-07-01", 10)], [bar("2026-07-02", 11)])
        self.assertEqual(len(merged), 2)
        self.assertEqual(stats["added_records"], 1)

    def test_idempotent_repeat(self):
        merged, stats = merge_bars([bar("2026-07-01", 10)], [bar("2026-07-01", 10)])
        self.assertEqual(len(merged), 1)
        self.assertEqual(stats["unchanged_records"], 1)

    def test_same_date_update(self):
        merged, stats = merge_bars([bar("2026-07-01", 10)], [bar("2026-07-01", 11)])
        self.assertEqual(merged[0].close, 11)
        self.assertEqual(stats["updated_records"], 1)

    def test_does_not_drop_older_history(self):
        merged, _ = merge_bars([bar("2026-06-01", 9), bar("2026-07-01", 10)], [bar("2026-07-02", 11)])
        self.assertEqual([item.date for item in merged], ["2026-06-01", "2026-07-01", "2026-07-02"])


if __name__ == "__main__":
    unittest.main()

