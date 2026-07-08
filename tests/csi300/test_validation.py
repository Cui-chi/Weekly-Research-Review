import unittest

from wir.scripts.csi300.models import DailyBar
from wir.scripts.csi300.validation import validate_bar


def bar(**overrides):
    values = {
        "date": "2026-07-01",
        "open": 10.0,
        "high": 12.0,
        "low": 9.0,
        "close": 11.0,
        "volume": 100.0,
        "amount": 200.0,
        "source": "eastmoney",
        "fetched_at": "now",
    }
    values.update(overrides)
    return DailyBar(**values)


class ValidationTests(unittest.TestCase):
    def test_normal_ohlc(self):
        self.assertEqual(validate_bar(bar()), [])

    def test_high_less_than_close(self):
        self.assertIn("high < close", validate_bar(bar(high=10.5, close=11.0)))

    def test_low_greater_than_open(self):
        self.assertIn("low > open", validate_bar(bar(low=10.5, open=10.0)))

    def test_close_zero(self):
        self.assertIn("close <= 0", validate_bar(bar(close=0.0)))

    def test_empty_value(self):
        self.assertIn("open is empty", validate_bar(bar(open=None)))


if __name__ == "__main__":
    unittest.main()

