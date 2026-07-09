"""Network precheck: distinguishes "no network" from "this data source failed".

Two layers:
  - general check: DNS + lightweight HTTPS probe against generic targets
    (baidu.com / apple.com). This is the gate that decides network_available.
  - module check: probes a handful of the module's own data-source hosts.
    Purely informational (per spec) — it never blocks execution; individual
    collector calls still make their own success/failure determination.

Never downloads full response bodies; prefers HEAD, falls back to a
range-limited GET only when HEAD is rejected. Total wall time is bounded by
`overall_timeout_seconds` so one slow endpoint cannot stall the whole check.
"""
from __future__ import annotations

import socket
import ssl
import time
from urllib import request
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse

from . import retry_config
from .time_utils import isoformat_shanghai


USER_AGENT = "Mozilla/5.0 WIR NetworkCheck"


def _ssl_context():
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


def _dns_resolves(hostname, timeout):
    try:
        socket.setdefaulttimeout(timeout)
        socket.getaddrinfo(hostname, 443)
        return True
    except socket.gaierror:
        return False
    except Exception:
        return False
    finally:
        socket.setdefaulttimeout(None)


def _head_or_get(url, timeout):
    """True if the HTTP path is reachable end to end (any status code counts —
    we're checking connectivity, not endpoint correctness)."""
    try:
        req = request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
        with request.urlopen(req, timeout=timeout, context=_ssl_context()):
            pass
        return True
    except HTTPError:
        return True  # server answered; network path works
    except URLError:
        try:
            req = request.Request(url, method="GET",
                                  headers={"User-Agent": USER_AGENT, "Range": "bytes=0-0"})
            with request.urlopen(req, timeout=timeout, context=_ssl_context()) as resp:
                resp.read(1)
            return True
        except HTTPError:
            return True
        except Exception:
            return False
    except Exception:
        return False


def _probe_targets(targets, timeout, started, overall_timeout):
    reachable, unreachable = [], []
    for url in targets:
        if time.monotonic() - started > overall_timeout:
            unreachable.append(url)
            continue
        host = urlparse(url).hostname
        ok = bool(host) and _dns_resolves(host, timeout) and _head_or_get(url, timeout)
        (reachable if ok else unreachable).append(url)
    return reachable, unreachable


def _check_general(general_targets, timeout, overall_timeout):
    started = time.monotonic()
    dns_available = False
    reachable, unreachable = [], []
    for url in general_targets:
        if time.monotonic() - started > overall_timeout:
            unreachable.append(url)
            continue
        host = urlparse(url).hostname
        resolved = bool(host) and _dns_resolves(host, timeout)
        if resolved:
            dns_available = True
        ok = resolved and _head_or_get(url, timeout)
        (reachable if ok else unreachable).append(url)
    return dns_available, reachable, unreachable, started


def run_network_precheck(module=None, policy=None, policy_path=None):
    """Structured precheck result — never a bare boolean.

    {network_available, dns_available, general_https_available,
     reachable_targets, unreachable_targets, module_targets_reachable,
     module_targets_total, checked_at, duration_ms, error_code, message}
    """
    policy = policy or retry_config.load_policy(policy_path)
    cfg = policy["network_check"]
    timeout = cfg["timeout_seconds"]
    overall_timeout = cfg.get("overall_timeout_seconds", timeout * 4)
    checked_at = isoformat_shanghai()

    dns_available, reachable, unreachable, started = _check_general(
        cfg["general_targets"], timeout, overall_timeout)
    general_https_available = bool(reachable)

    mod_targets = retry_config.module_targets(policy, module) if module else []
    module_reachable, module_unreachable = [], list(mod_targets)
    if general_https_available and mod_targets:
        module_reachable, module_unreachable = _probe_targets(
            mod_targets, timeout, started, overall_timeout)

    duration_ms = int((time.monotonic() - started) * 1000)
    network_available = dns_available and general_https_available

    if not dns_available:
        error_code = "DNS_RESOLUTION_FAILED"
        message = "DNS解析失败：通用检测目标均无法解析域名"
    elif not general_https_available:
        error_code = "GENERAL_HTTPS_UNAVAILABLE"
        message = "DNS可解析但无法建立通用HTTPS连接"
    else:
        error_code = None
        message = "网络可用"

    return {
        "network_available": network_available,
        "dns_available": dns_available,
        "general_https_available": general_https_available,
        "reachable_targets": reachable + module_reachable,
        "unreachable_targets": unreachable + module_unreachable,
        "module_targets_reachable": len(module_reachable),
        "module_targets_total": len(mod_targets),
        "checked_at": checked_at,
        "duration_ms": duration_ms,
        "error_code": error_code,
        "message": message,
    }
