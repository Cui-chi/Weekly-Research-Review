from __future__ import annotations

import unittest

from wir.scripts.valuation.parsers import (
    NoData,
    parse_index_perf_pe,
    parse_valuation_snapshot_pb,
)


def perf_payload(rows):
    return {"code": "200", "msg": "Success", "data": rows}


def perf_row(date="20260707", code="000300", peg=14.45, pe=14.79):
    return {"tradeDate": date, "indexCode": code, "peg": peg, "pe": pe}


def snapshot_payload(rows, trade_date="20260707"):
    return {"code": "200", "data": {"tradeDate": trade_date, "indexValuations": rows}}


class PerfParserTests(unittest.TestCase):
    def test_normal_response(self):
        result = parse_index_perf_pe(perf_payload([perf_row()]), "000300")
        self.assertEqual(result, [("2026-07-07", 14.45)])

    def test_reads_ttm_field_not_static(self):
        # peg(TTM)=10, pe(static)=99: parser must return the TTM caliber only.
        result = parse_index_perf_pe(perf_payload([perf_row(peg=10.0, pe=99.0)]), "000300")
        self.assertEqual(result[0][1], 10.0)

    def test_empty_response(self):
        with self.assertRaises(NoData):
            parse_index_perf_pe(perf_payload([]), "000300")

    def test_missing_pe_field(self):
        row = {"tradeDate": "20260707", "indexCode": "000300"}
        with self.assertRaises(ValueError):
            parse_index_perf_pe(perf_payload([row]), "000300")

    def test_invalid_pe_value(self):
        with self.assertRaises(ValueError):
            parse_index_perf_pe(perf_payload([perf_row(peg="abc")]), "000300")

    def test_duplicate_dates(self):
        with self.assertRaises(ValueError):
            parse_index_perf_pe(perf_payload([perf_row(), perf_row()]), "000300")

    def test_wrong_index_code_rejected(self):
        # Caliber/identity guard: a payload for another index must not be accepted.
        with self.assertRaises(ValueError):
            parse_index_perf_pe(perf_payload([perf_row(code="000905")]), "000300")

    def test_error_code_rejected(self):
        payload = {"code": "500", "msg": "err", "data": []}
        with self.assertRaises(ValueError):
            parse_index_perf_pe(payload, "000300")


class SnapshotParserTests(unittest.TestCase):
    def test_normal_pb(self):
        rows = [{"indexName": "沪深300", "pb": 1.42}, {"indexName": "中证500", "pb": 2.4}]
        self.assertEqual(parse_valuation_snapshot_pb(snapshot_payload(rows), "沪深300"),
                         ("2026-07-07", 1.42))

    def test_index_not_covered_returns_none(self):
        # 中证A500 is not in the official snapshot: explicit None, never a guess.
        rows = [{"indexName": "沪深300", "pb": 1.42}]
        self.assertIsNone(parse_valuation_snapshot_pb(snapshot_payload(rows), "中证A500"))

    def test_snapshot_name_none_returns_none(self):
        rows = [{"indexName": "沪深300", "pb": 1.42}]
        self.assertIsNone(parse_valuation_snapshot_pb(snapshot_payload(rows), None))

    def test_empty_snapshot(self):
        with self.assertRaises(NoData):
            parse_valuation_snapshot_pb(snapshot_payload([]), "沪深300")

    def test_invalid_pb(self):
        rows = [{"indexName": "沪深300", "pb": "-"}]
        with self.assertRaises(ValueError):
            parse_valuation_snapshot_pb(snapshot_payload(rows), "沪深300")


if __name__ == "__main__":
    unittest.main()
