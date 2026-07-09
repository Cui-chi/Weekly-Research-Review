from __future__ import annotations

import json
import os
import signal

from .config import LOCK_FILE
from .execution_store import atomic_write_json
from .time_utils import isoformat_shanghai, parse_iso


class LockBusy(Exception):
    pass


def _pid_alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False
    except Exception:
        return False


def _is_stale(payload, stale_seconds=6 * 60 * 60):
    pid = payload.get("pid")
    if pid and _pid_alive(pid):
        return False
    started = parse_iso(payload.get("started_at")) if payload.get("started_at") else None
    if not started:
        return True
    age = (parse_iso(isoformat_shanghai()) - started).total_seconds()
    return age > stale_seconds or not pid


def acquire_lock(execution_id, stale_seconds=6 * 60 * 60, lock_file=None, root_execution_id=None):
    lock_file = lock_file or LOCK_FILE
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "pid": os.getpid(),
        "started_at": isoformat_shanghai(),
        "execution_id": execution_id,
        "root_execution_id": root_execution_id or execution_id,
    }
    try:
        fd = os.open(str(lock_file), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
        return True
    except FileExistsError:
        try:
            current = json.loads(lock_file.read_text(encoding="utf-8"))
        except Exception:
            current = {}
        if _is_stale(current, stale_seconds=stale_seconds):
            try:
                lock_file.unlink()
            except FileNotFoundError:
                pass
            return acquire_lock(execution_id, stale_seconds=stale_seconds, lock_file=lock_file,
                                root_execution_id=root_execution_id)
        raise LockBusy("active lock exists for execution %s" % current.get("execution_id"))


def release_lock(execution_id=None, force=False, lock_file=None):
    lock_file = lock_file or LOCK_FILE
    if not lock_file.exists():
        return False
    try:
        current = json.loads(lock_file.read_text(encoding="utf-8"))
    except Exception:
        current = {}
    if force or not execution_id or current.get("execution_id") == execution_id:
        lock_file.unlink()
        return True
    return False

