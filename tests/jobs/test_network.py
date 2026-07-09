from __future__ import annotations

import socket
import unittest
from unittest import mock
from urllib.error import HTTPError, URLError

from wir.scripts.jobs import network


def policy(general=None, module_targets=None, timeout=5, overall_timeout=12):
    return {
        "network_check": {
            "timeout_seconds": timeout,
            "overall_timeout_seconds": overall_timeout,
            "general_targets": general or ["https://a.example", "https://b.example"],
            "module_targets": module_targets or {"A_SHARE": ["https://src1.example", "https://src2.example"]},
        },
        "retry": {"max_retries": 3, "delays_minutes": [10, 30, 60]},
        "network_window": {"offline_start": "18:00", "online_start": "09:00", "timezone": "Asia/Shanghai"},
    }


class NetworkPrecheckTests(unittest.TestCase):
    def test_dns_and_https_ok(self):
        with mock.patch.object(network, "_dns_resolves", return_value=True), \
             mock.patch.object(network, "_head_or_get", return_value=True):
            result = network.run_network_precheck(module="A_SHARE", policy=policy())
        self.assertTrue(result["network_available"])
        self.assertTrue(result["dns_available"])
        self.assertTrue(result["general_https_available"])
        self.assertIsNone(result["error_code"])
        self.assertIn("checked_at", result)
        self.assertIsInstance(result["duration_ms"], int)

    def test_dns_totally_fails(self):
        with mock.patch.object(network, "_dns_resolves", return_value=False):
            result = network.run_network_precheck(module="A_SHARE", policy=policy())
        self.assertFalse(result["network_available"])
        self.assertFalse(result["dns_available"])
        self.assertEqual(result["error_code"], "DNS_RESOLUTION_FAILED")
        # 不是布尔值，是结构化结果
        self.assertIn("message", result)
        self.assertIn("unreachable_targets", result)

    def test_dns_ok_but_https_fails(self):
        with mock.patch.object(network, "_dns_resolves", return_value=True), \
             mock.patch.object(network, "_head_or_get", return_value=False):
            result = network.run_network_precheck(module="A_SHARE", policy=policy())
        self.assertFalse(result["network_available"])
        self.assertTrue(result["dns_available"])
        self.assertFalse(result["general_https_available"])
        self.assertEqual(result["error_code"], "GENERAL_HTTPS_UNAVAILABLE")

    def test_head_fails_get_falls_back(self):
        # HEAD raises URLError, GET (range) succeeds -> reachable
        call_log = []

        def fake_urlopen(req, timeout=None, context=None):
            call_log.append(req.get_method())
            if req.get_method() == "HEAD":
                raise URLError("head not supported")
            return mock.MagicMock(__enter__=lambda s: mock.MagicMock(read=lambda n=None: b"x"),
                                  __exit__=lambda s, *a: None)

        with mock.patch("wir.scripts.jobs.network.request.urlopen", side_effect=fake_urlopen):
            ok = network._head_or_get("https://example.com", 5)
        self.assertTrue(ok)
        self.assertEqual(call_log, ["HEAD", "GET"])

    def test_http_error_counts_as_reachable(self):
        # A 404/500 still proves the network path works end to end.
        def fake_urlopen(req, timeout=None, context=None):
            raise HTTPError(req.full_url, 404, "not found", None, None)

        with mock.patch("wir.scripts.jobs.network.request.urlopen", side_effect=fake_urlopen):
            ok = network._head_or_get("https://example.com", 5)
        self.assertTrue(ok)

    def test_single_target_timeout_does_not_hang_whole_check(self):
        calls = {"n": 0}

        def flaky_dns(host, timeout):
            calls["n"] += 1
            return host == "b.example"  # first host times out/fails, second works

        with mock.patch.object(network, "_dns_resolves", side_effect=flaky_dns), \
             mock.patch.object(network, "_head_or_get", return_value=True):
            result = network.run_network_precheck(module=None, policy=policy())
        self.assertTrue(result["network_available"])
        self.assertIn("https://b.example", result["reachable_targets"])
        self.assertIn("https://a.example", result["unreachable_targets"])

    def test_partial_module_targets_reachable_still_informational_only(self):
        with mock.patch.object(network, "_dns_resolves", return_value=True), \
             mock.patch.object(network, "_head_or_get",
                               side_effect=lambda url, t: "src2" not in url):
            result = network.run_network_precheck(module="A_SHARE", policy=policy())
        # 通用网络可用即可执行；模块目标部分可达不阻塞、也不产生 error_code
        self.assertTrue(result["network_available"])
        self.assertIsNone(result["error_code"])
        self.assertEqual(result["module_targets_reachable"], 1)
        self.assertEqual(result["module_targets_total"], 2)

    def test_all_module_targets_unreachable_does_not_block(self):
        with mock.patch.object(network, "_dns_resolves", return_value=True), \
             mock.patch.object(network, "_head_or_get",
                               side_effect=lambda url, t: "src" not in url):
            # general targets a/b reachable; module targets (src1/src2) unreachable
            result = network.run_network_precheck(module="A_SHARE", policy=policy())
        self.assertTrue(result["network_available"])
        self.assertEqual(result["module_targets_reachable"], 0)

    def test_overall_timeout_bounds_total_checks(self):
        # 模拟耗时超过 overall_timeout 后，后续目标不再探测，直接标记不可达
        times = iter([0, 0, 100, 100, 100, 100, 100, 100])  # jumps way past overall_timeout=12

        def fake_monotonic():
            return next(times, 100)

        with mock.patch("wir.scripts.jobs.network.time.monotonic", side_effect=fake_monotonic), \
             mock.patch.object(network, "_dns_resolves", return_value=True) as dns_mock, \
             mock.patch.object(network, "_head_or_get", return_value=True):
            result = network.run_network_precheck(
                module=None,
                policy=policy(general=["https://a.example", "https://b.example", "https://c.example"]))
        # 第一个目标探测后时间就跳到超预算，后续目标应被直接标记不可达而不再探测
        self.assertLessEqual(dns_mock.call_count, 2)
        self.assertTrue(len(result["unreachable_targets"]) >= 1)

    def test_no_full_response_body_downloaded(self):
        # GET fallback only reads 1 byte (range request); never .read() the full body.
        read_calls = []

        class FakeResp:
            def read(self, n=None):
                read_calls.append(n)
                return b"x"
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=None, context=None):
            if req.get_method() == "HEAD":
                raise URLError("no head")
            self.assertEqual(req.get_header("Range"), "bytes=0-0")
            return FakeResp()

        with mock.patch("wir.scripts.jobs.network.request.urlopen", side_effect=fake_urlopen):
            network._head_or_get("https://example.com", 5)
        self.assertEqual(read_calls, [1])


if __name__ == "__main__":
    unittest.main()
