"""Deprecated thin wrapper.

Module-level aggregation moved to ``wir.scripts.module_facts`` (the unified
builder). This module no longer aggregates indicators or writes the module file
on its own; it only delegates to the unified builder so any lingering imports
keep working. Remove once all callers use ``wir.scripts.module_facts`` directly.
"""
from __future__ import annotations

from wir.scripts.module_facts.a_share_builder import build_module_facts as _build_unified
from wir.scripts.module_facts.storage import write_module_facts_atomic


def build_and_write_module(module="A_SHARE", week_id=None):
    """Delegate entirely to the unified builder (build + atomic write)."""
    module_dict = _build_unified(module, week_id=week_id)
    write_module_facts_atomic(module_dict, module=module)
    return module_dict
