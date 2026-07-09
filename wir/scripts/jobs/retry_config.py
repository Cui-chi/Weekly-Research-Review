"""Loader for wir/config/job_retry_policy.json.

Kept intentionally dumb: read + validate shape, no business logic. Tests pass
an explicit `path` to point at a fixture instead of monkeypatching globals.
"""
from __future__ import annotations

import json
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[3]
DEFAULT_POLICY_PATH = ROOT_DIR / "wir" / "config" / "job_retry_policy.json"

REQUIRED_TOP_KEYS = ("network_check", "retry", "network_window")


def load_policy(path=None):
    path = path or DEFAULT_POLICY_PATH
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    for key in REQUIRED_TOP_KEYS:
        if key not in payload:
            raise KeyError("job_retry_policy.json missing required key: %s" % key)
    return payload


def module_targets(policy, module):
    return (policy.get("network_check", {}).get("module_targets") or {}).get(module, [])


def retry_delays(policy):
    return policy["retry"]["delays_minutes"]


def max_retries(policy):
    return policy["retry"]["max_retries"]
