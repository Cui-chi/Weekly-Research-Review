from __future__ import annotations

import socket
import unittest
from urllib.error import HTTPError, URLError

from wir.scripts.jobs.errors import (
    NETWORK_LEVEL_CODES,
    RETRYABLE_CODES,
    STEP_LEVEL_RETRYABLE_CODES,
    classify_exception,
    friendly_message,
)


class ErrorClassificationTests(unittest.TestCase):
    def test_dns_gaierror(self):
        self.assertEqual(classify_exception(socket.gaierror("nodename nor servname provided")),
                         "DNS_RESOLUTION_FAILED")

    def test_urlerror_wrapping_gaierror(self):
        exc = URLError(socket.gaierror("nodename nor servname provided, or not known"))
        self.assertEqual(classify_exception(exc), "DNS_RESOLUTION_FAILED")

    def test_urlerror_network_unreachable(self):
        exc = URLError(OSError("Network is unreachable"))
        self.assertEqual(classify_exception(exc), "NETWORK_UNAVAILABLE")

    def test_socket_timeout(self):
        self.assertEqual(classify_exception(socket.timeout("timed out")), "SOURCE_TIMEOUT")

    def test_timeout_error(self):
        self.assertEqual(classify_exception(TimeoutError("timed out")), "SOURCE_TIMEOUT")

    def test_urlerror_wrapping_timeout(self):
        exc = URLError(socket.timeout("timed out"))
        self.assertEqual(classify_exception(exc), "SOURCE_TIMEOUT")

    def test_http_error_500(self):
        exc = HTTPError("https://example.com", 500, "Internal Server Error", None, None)
        self.assertEqual(classify_exception(exc), "SOURCE_HTTP_ERROR")

    def test_http_error_404(self):
        exc = HTTPError("https://example.com", 404, "Not Found", None, None)
        self.assertEqual(classify_exception(exc), "SOURCE_HTTP_ERROR")

    def test_empty_response_no_data(self):
        class NoData(Exception):
            pass
        self.assertEqual(classify_exception(NoData("empty")), "SOURCE_EMPTY_RESPONSE")

    def test_parse_failure_value_error(self):
        self.assertEqual(classify_exception(ValueError("unexpected field count")), "SOURCE_PARSE_ERROR")

    def test_validation_failed(self):
        self.assertEqual(
            classify_exception(ValueError("NASDAQ100 validation failed: ['date is duplicated']")),
            "SOURCE_VALIDATION_FAILED")

    def test_generic_urlerror_source_unreachable(self):
        exc = URLError("some odd connection issue")
        self.assertEqual(classify_exception(exc), "SOURCE_UNREACHABLE")

    def test_generic_exception_falls_back_source_unreachable(self):
        self.assertEqual(classify_exception(RuntimeError("boom")), "SOURCE_UNREACHABLE")

    def test_code_sets_disjoint_and_documented(self):
        self.assertEqual(set(NETWORK_LEVEL_CODES) & set(STEP_LEVEL_RETRYABLE_CODES), set())
        self.assertEqual(set(RETRYABLE_CODES), set(NETWORK_LEVEL_CODES) | set(STEP_LEVEL_RETRYABLE_CODES))
        for code in ("SOURCE_PARSE_ERROR", "SOURCE_VALIDATION_FAILED", "SOURCE_UNREACHABLE"):
            self.assertNotIn(code, RETRYABLE_CODES)

    def test_friendly_message_never_raw_traceback(self):
        msg = friendly_message("NETWORK_UNAVAILABLE")
        self.assertNotIn("nodename", msg)
        self.assertNotIn("Traceback", msg)
        self.assertEqual(msg, "当前无可用网络，任务等待重试")

    def test_friendly_message_unknown_code_has_fallback(self):
        self.assertEqual(friendly_message(None, fallback="占位"), "占位")


if __name__ == "__main__":
    unittest.main()
