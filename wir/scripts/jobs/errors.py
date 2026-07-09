"""Unified error classification for job failures.

The point: a DNS failure and a Yahoo 500 are both "exceptions" but call for
completely different responses (wait for network vs. mark this source
failed). Every exception that escapes a collection step is run through
`classify_exception` before it is recorded, so execution records and the page
show a real category instead of a raw Python exception name.
"""
from __future__ import annotations

import socket
from urllib.error import HTTPError, URLError


ERROR_CODES = (
    "NETWORK_UNAVAILABLE",
    "DNS_RESOLUTION_FAILED",
    "GENERAL_HTTPS_UNAVAILABLE",
    "SOURCE_UNREACHABLE",
    "SOURCE_TIMEOUT",
    "SOURCE_HTTP_ERROR",
    "SOURCE_EMPTY_RESPONSE",
    "SOURCE_PARSE_ERROR",
    "SOURCE_VALIDATION_FAILED",
)

# Network-level: redo the network precheck before retrying (don't hammer the
# remote source while the network itself is down).
NETWORK_LEVEL_CODES = ("NETWORK_UNAVAILABLE", "DNS_RESOLUTION_FAILED", "GENERAL_HTTPS_UNAVAILABLE")
# Step-level: network is confirmed up; retry is aimed at the flaky source itself.
STEP_LEVEL_RETRYABLE_CODES = ("SOURCE_TIMEOUT", "SOURCE_HTTP_ERROR", "SOURCE_EMPTY_RESPONSE")
RETRYABLE_CODES = NETWORK_LEVEL_CODES + STEP_LEVEL_RETRYABLE_CODES

_NETWORK_UNAVAILABLE_MARKERS = (
    "network is unreachable", "no route to host", "connection refused",
)

FRIENDLY_MESSAGES = {
    "NETWORK_UNAVAILABLE": "当前无可用网络，任务等待重试",
    "DNS_RESOLUTION_FAILED": "DNS解析失败，任务等待重试",
    "GENERAL_HTTPS_UNAVAILABLE": "通用网络不可用，任务等待重试",
    "SOURCE_UNREACHABLE": "数据源暂时不可达",
    "SOURCE_TIMEOUT": "数据源请求超时",
    "SOURCE_HTTP_ERROR": "数据源返回错误状态码",
    "SOURCE_EMPTY_RESPONSE": "数据源返回空数据",
    "SOURCE_PARSE_ERROR": "数据解析失败",
    "SOURCE_VALIDATION_FAILED": "数据校验未通过",
}


class NetworkPrecheckFailed(Exception):
    """Raised by the retry orchestrator's own precheck gate — never by a collector."""

    def __init__(self, error_code, message, detail=None):
        super().__init__(message)
        self.error_code = error_code
        self.detail = detail or {}


def classify_exception(exc):
    if isinstance(exc, NetworkPrecheckFailed):
        return exc.error_code
    if isinstance(exc, socket.gaierror):
        return "DNS_RESOLUTION_FAILED"
    if isinstance(exc, (socket.timeout, TimeoutError)):
        return "SOURCE_TIMEOUT"
    if isinstance(exc, HTTPError):
        return "SOURCE_HTTP_ERROR"
    if isinstance(exc, URLError):
        reason = exc.reason
        if isinstance(reason, socket.gaierror):
            return "DNS_RESOLUTION_FAILED"
        if isinstance(reason, (socket.timeout, TimeoutError)):
            return "SOURCE_TIMEOUT"
        text = str(reason).lower()
        if any(marker in text for marker in _NETWORK_UNAVAILABLE_MARKERS):
            return "NETWORK_UNAVAILABLE"
        return "SOURCE_UNREACHABLE"

    class_name = exc.__class__.__name__
    if class_name == "NoData":
        return "SOURCE_EMPTY_RESPONSE"

    message = str(exc)
    if "validation failed" in message or "validate" in class_name.lower():
        return "SOURCE_VALIDATION_FAILED"
    if isinstance(exc, ValueError):
        return "SOURCE_PARSE_ERROR"
    return "SOURCE_UNREACHABLE"


def friendly_message(error_code, fallback=None):
    return FRIENDLY_MESSAGES.get(error_code, fallback or "未知错误")
