from __future__ import annotations

import unittest
from datetime import date

from wir.scripts.us_equity.parsers import (
    NoData,
    parse_cboe_vix_csv,
    parse_fred_csv,
    parse_yahoo_chart,
)


class FredParserTests(unittest.TestCase):
    def test_normal(self):
        text = "observation_date,DGS10\n2026-07-06,4.48\n2026-07-07,4.55\n"
        self.assertEqual(parse_fred_csv(text, "DGS10"),
                         [("2026-07-06", 4.48), ("2026-07-07", 4.55)])

    def test_empty_string_missing_marker_skipped(self):
        # fredgraph.csv 的节假日缺失为标空字符串；绝不能写0
        text = "observation_date,DGS10\n2026-07-03,\n2026-07-06,4.48\n"
        result = parse_fred_csv(text, "DGS10")
        self.assertEqual(result, [("2026-07-06", 4.48)])
        self.assertNotIn(0.0, [value for _, value in result])

    def test_dot_missing_marker_skipped(self):
        text = "observation_date,DFII10\n2026-07-03,.\n2026-07-06,2.24\n"
        self.assertEqual(parse_fred_csv(text, "DFII10"), [("2026-07-06", 2.24)])

    def test_negative_real_yield_is_legal(self):
        text = "observation_date,DFII10\n2026-07-06,-1.08\n"
        self.assertEqual(parse_fred_csv(text, "DFII10"), [("2026-07-06", -1.08)])

    def test_wrong_series_header_rejected(self):
        text = "observation_date,SP500\n2026-07-06,7537.43\n"
        with self.assertRaises(ValueError):
            parse_fred_csv(text, "DGS10")

    def test_duplicate_date_rejected(self):
        text = "observation_date,DGS10\n2026-07-06,4.48\n2026-07-06,4.49\n"
        with self.assertRaises(ValueError):
            parse_fred_csv(text, "DGS10")

    def test_all_missing_raises_nodata(self):
        text = "observation_date,DGS10\n2026-07-03,\n2026-07-04,.\n"
        with self.assertRaises(NoData):
            parse_fred_csv(text, "DGS10")

    def test_empty_document(self):
        with self.assertRaises(NoData):
            parse_fred_csv("", "DGS10")

    def test_non_numeric_value_rejected(self):
        text = "observation_date,DGS10\n2026-07-06,abc\n"
        with self.assertRaises(ValueError):
            parse_fred_csv(text, "DGS10")


class CboeVixParserTests(unittest.TestCase):
    HEADER = "DATE,OPEN,HIGH,LOW,CLOSE\n"

    def test_normal(self):
        text = self.HEADER + "07/07/2026,15.87,16.64,15.53,16.13\n07/08/2026,16.55,18.91,16.35,16.90\n"
        rows = parse_cboe_vix_csv(text)
        self.assertEqual(rows[0][0], "2026-07-07")
        self.assertEqual(rows[1], ("2026-07-08", 16.55, 18.91, 16.35, 16.90))

    def test_header_change_rejected(self):
        with self.assertRaises(ValueError):
            parse_cboe_vix_csv("DATE,CLOSE\n07/08/2026,16.90\n")

    def test_duplicate_date_rejected(self):
        text = self.HEADER + "07/08/2026,16,17,15,16\n07/08/2026,16,17,15,16\n"
        with self.assertRaises(ValueError):
            parse_cboe_vix_csv(text)

    def test_empty(self):
        with self.assertRaises(NoData):
            parse_cboe_vix_csv(self.HEADER)


class YahooChartParserTests(unittest.TestCase):
    def payload(self, symbol="^NDX", timestamps=None, quote=None):
        return {"chart": {"result": [{
            "meta": {"symbol": symbol},
            "timestamp": timestamps or [],
            "indicators": {"quote": [quote or {}]},
        }], "error": None}}

    def test_normal_and_ny_date(self):
        # 1783603800 = 2026-07-09 09:30 ET（13:30 UTC，夏令时-4，zoneinfo换算）
        ts = [1783603800]
        quote = {"open": [29030.33], "high": [29280.58], "low": [28814.57],
                 "close": [29252.56], "volume": [1220128000]}
        bars = parse_yahoo_chart(self.payload(timestamps=ts, quote=quote), "^NDX")
        self.assertEqual(len(bars), 1)
        self.assertEqual(bars[0][4], 29252.56)

    def test_wrong_symbol_rejected(self):
        with self.assertRaises(ValueError):
            parse_yahoo_chart(self.payload(symbol="^GSPC", timestamps=[1783603800],
                                           quote={"open": [1], "high": [1], "low": [1],
                                                  "close": [1], "volume": [1]}), "^NDX")

    def test_incomplete_ny_day_dropped(self):
        ts = [1783603800]  # 2026-07-09 NY
        quote = {"open": [1.0], "high": [2.0], "low": [0.5], "close": [1.5], "volume": [10]}
        with self.assertRaises(NoData):
            parse_yahoo_chart(self.payload(timestamps=ts, quote=quote), "^NDX",
                              drop_incomplete_before=date(2026, 7, 7))

    def test_null_padded_holiday_skipped(self):
        ts = [1783603800, 1783690200]
        quote = {"open": [1.0, None], "high": [2.0, None], "low": [0.5, None],
                 "close": [1.5, None], "volume": [10, None]}
        bars = parse_yahoo_chart(self.payload(timestamps=ts, quote=quote), "^NDX")
        self.assertEqual(len(bars), 1)

    def test_empty_result(self):
        with self.assertRaises(NoData):
            parse_yahoo_chart({"chart": {"result": None, "error": {"code": "Not Found"}}}, "^NDX")


if __name__ == "__main__":
    unittest.main()
