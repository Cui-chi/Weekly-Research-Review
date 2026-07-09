from __future__ import annotations

import json
import os
import re

from . import config
from .storage import write_module_facts_atomic
from .time_utils import isoformat_shanghai


ARCHIVE_ROOT = config.DATA_DIR / "archive" / "modules"

REQUIRED_MODULE_KEYS = (
    "module", "week_id", "module_completeness", "module_confidence",
    "facts", "generated_at", "builder_version",
)

_FILENAME_RE = re.compile(r"^(?P<week>\d{4}-W\d{2})-v(?P<version>\d+)\.json$")


class ArchiveError(Exception):
    pass


def archive_dir(module):
    return ARCHIVE_ROOT / module


def list_archives(module):
    """[(week_id, version, path)] sorted by week then version."""
    directory = archive_dir(module)
    if not directory.exists():
        return []
    entries = []
    for path in directory.iterdir():
        match = _FILENAME_RE.match(path.name)
        if match:
            entries.append((match.group("week"), int(match.group("version")), path))
    return sorted(entries, key=lambda item: (item[0], item[1]))


def _validate_module_dict(module_dict):
    for key in REQUIRED_MODULE_KEYS:
        if key not in module_dict:
            raise ArchiveError("module fact is missing required key: %s" % key)
    if not module_dict.get("week_id"):
        raise ArchiveError("module fact has no week_id; refusing to archive")


def _data_cutoff(module_dict):
    """Latest observation/trade date across facts; falls back to generated_at."""
    dates = []
    for fact in module_dict.get("facts", []):
        for key in ("latest_trade_date", "latest_observation_date", "current_week_last_trade_date"):
            value = fact.get(key)
            if value:
                dates.append(value)
    return max(dates) if dates else module_dict.get("generated_at", "")[:10]


def archive_module(module="A_SHARE", module_dict=None, allow_partial=False,
                   new_version=False, archived_at=None):
    """Archive the current module fact as an immutable weekly snapshot.

    - Refuses to archive a partial week unless allow_partial=True.
    - Refuses to overwrite an existing version; new_version=True appends v+1.
    - Validates structure before writing; writes atomically; chmod read-only.
    """
    if module_dict is None:
        path = config.module_fact_path(module)
        if not path.exists():
            raise ArchiveError("module fact file does not exist: %s" % path)
        module_dict = json.loads(path.read_text(encoding="utf-8"))
    _validate_module_dict(module_dict)

    if module_dict.get("partial_week") and not allow_partial:
        raise ArchiveError(
            "refusing to archive a partial week (%s); pass allow_partial to override"
            % module_dict.get("week_id")
        )

    week_id = module_dict["week_id"]
    existing_versions = [v for w, v, _ in list_archives(module) if w == week_id]
    if existing_versions:
        if not new_version:
            raise ArchiveError(
                "archive for %s already exists (latest v%s); refusing to overwrite. "
                "Pass new_version to create v%s." % (week_id, max(existing_versions), max(existing_versions) + 1)
            )
        version = max(existing_versions) + 1
    else:
        version = 1

    payload = {
        "archive_metadata": {
            "module": module,
            "week_id": week_id,
            "version": version,
            "archived_at": archived_at or isoformat_shanghai(),
            "data_cutoff": _data_cutoff(module_dict),
            "builder_version": module_dict.get("builder_version"),
            "module_completeness": module_dict.get("module_completeness", {}).get("status"),
            "module_confidence": module_dict.get("module_confidence", {}).get("level"),
            "partial_week": bool(module_dict.get("partial_week")),
        },
        "module_fact": module_dict,
    }
    target = archive_dir(module) / ("%s-v%s.json" % (week_id, version))
    write_module_facts_atomic(payload, path=target)
    os.chmod(target, 0o444)  # archives are immutable snapshots
    return payload, target


def read_archive(path):
    payload = json.loads(path.read_text(encoding="utf-8"))
    if "archive_metadata" not in payload or "module_fact" not in payload:
        raise ArchiveError("invalid archive file: %s" % path)
    return payload
