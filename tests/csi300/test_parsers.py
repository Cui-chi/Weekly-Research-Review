import unittest

from wir.scripts.csi300.parsers import parse_eastmoney_klines


class ParserTests(unittest.TestCase):
    def test_parse_normal_eastmoney_response(self):
        payload = {"data": {"klines": ["2026-07-01,4000,4010,4020,3990,100,200,0,0,0,0"]}}
        bars = parse_eastmoney_klines(payload, "2026-07-08T10:00:00+08:00")
        self.assertEqual(len(bars), 1)
        self.assertEqual(bars[0].date, "2026-07-01")
        self.assertEqual(bars[0].close, 4010.0)

    def test_empty_klines_fails(self):
        with self.assertRaises(ValueError):
            parse_eastmoney_klines({"data": {"klines": []}}, "now")

    def test_insufficient_fields_fails(self):
        with self.assertRaises(ValueError):
            parse_eastmoney_klines({"data": {"klines": ["2026-07-01,1,2"]}}, "now")

    def test_invalid_numeric_fails(self):
        with self.assertRaises(ValueError):
            parse_eastmoney_klines({"data": {"klines": ["2026-07-01,bad,2,3,1,100,200"]}}, "now")

    def test_duplicate_date_fails(self):
        payload = {"data": {"klines": [
            "2026-07-01,1,2,3,1,100,200",
            "2026-07-01,1,2,3,1,100,200",
        ]}}
        with self.assertRaises(ValueError):
            parse_eastmoney_klines(payload, "now")


if __name__ == "__main__":
    unittest.main()

