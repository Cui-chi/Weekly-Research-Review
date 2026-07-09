from __future__ import annotations

import unittest

from wir.scripts.market_turnover.parsers import (
    NoTradingData,
    parse_sse_stock_amount,
    parse_szse_stock_amount,
    yi_to_cny,
)


def sse_payload(rows):
    return {"result": rows}


def szse_payload(rows):
    return [{"data": rows}, {"data": []}]


class SSEParserTests(unittest.TestCase):
    def test_normal_response(self):
        payload = sse_payload([{"PRODUCT_CODE": "17", "TRADE_AMT": "11982.05"}])
        self.assertAlmostEqual(parse_sse_stock_amount(payload), 11982.05 * 1e8)

    def test_yi_to_cny_conversion(self):
        self.assertEqual(yi_to_cny(1), 100000000)
        payload = sse_payload([{"PRODUCT_CODE": "17", "TRADE_AMT": "1"}])
        self.assertEqual(parse_sse_stock_amount(payload), 100000000)

    def test_missing_unit_field(self):
        payload = sse_payload([{"PRODUCT_CODE": "17"}])
        with self.assertRaises(ValueError):
            parse_sse_stock_amount(payload)

    def test_invalid_number(self):
        payload = sse_payload([{"PRODUCT_CODE": "17", "TRADE_AMT": "abc"}])
        with self.assertRaises(ValueError):
            parse_sse_stock_amount(payload)

    def test_empty_response_is_non_trading(self):
        with self.assertRaises(NoTradingData):
            parse_sse_stock_amount(sse_payload([]))

    def test_stock_product_code_selected(self):
        payload = sse_payload([
            {"PRODUCT_CODE": "01", "TRADE_AMT": "7656.23"},
            {"PRODUCT_CODE": "17", "TRADE_AMT": "11982.05"},
        ])
        self.assertAlmostEqual(parse_sse_stock_amount(payload), 11982.05 * 1e8)

    def test_wrong_caliber_missing_stock_row_fails(self):
        # Only a whole-market style row present, no stock aggregate -> must fail.
        payload = sse_payload([{"PRODUCT_CODE": "99", "TRADE_AMT": "50000.0"}])
        with self.assertRaises(ValueError):
            parse_sse_stock_amount(payload)

    def test_unexpected_unit_fails(self):
        payload = sse_payload([{"PRODUCT_CODE": "17", "TRADE_AMT": "1"}])
        with self.assertRaises(ValueError):
            parse_sse_stock_amount(payload, unit="元")


class SZSEParserTests(unittest.TestCase):
    def test_normal_response(self):
        payload = szse_payload([{"lbmc": "股票", "cjje": "13,869.11"}])
        self.assertAlmostEqual(parse_szse_stock_amount(payload), 13869.11 * 1e8)

    def test_comma_and_yi_conversion(self):
        payload = szse_payload([{"lbmc": "股票", "cjje": "1,000.00"}])
        self.assertEqual(parse_szse_stock_amount(payload), 1000 * 1e8)

    def test_invalid_number(self):
        payload = szse_payload([{"lbmc": "股票", "cjje": "--"}])
        with self.assertRaises(ValueError):
            parse_szse_stock_amount(payload)

    def test_empty_response_is_non_trading(self):
        with self.assertRaises(NoTradingData):
            parse_szse_stock_amount([{"data": []}])

    def test_stock_row_selected_not_fund_or_bond(self):
        payload = szse_payload([
            {"lbmc": "股票", "cjje": "13,869.11"},
            {"lbmc": "基金", "cjje": "1,597.04"},
            {"lbmc": "债券", "cjje": "3,630.89"},
            {"lbmc": "期权", "cjje": "22.02"},
        ])
        # Must pick only the 股票 aggregate, never fund/bond/option rows.
        self.assertAlmostEqual(parse_szse_stock_amount(payload), 13869.11 * 1e8)

    def test_indented_label_not_mistaken_for_top_level(self):
        # A nested '主板A股' row (indented with &nbsp;) must NOT be chosen as 股票.
        payload = szse_payload([
            {"lbmc": "&nbsp;&nbsp;主板A股", "cjje": "7,593.94"},
            {"lbmc": "基金", "cjje": "1,597.04"},
        ])
        with self.assertRaises(ValueError):
            parse_szse_stock_amount(payload)

    def test_missing_stock_row_fails(self):
        payload = szse_payload([{"lbmc": "基金", "cjje": "1,597.04"}])
        with self.assertRaises(ValueError):
            parse_szse_stock_amount(payload)


if __name__ == "__main__":
    unittest.main()
