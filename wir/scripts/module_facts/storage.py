from __future__ import annotations

import json
import os
import tempfile

from . import config


def read_module_facts(path):
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def write_module_facts_atomic(module_dict, path=None, module=None):
    """Serialize -> validate JSON -> write temp -> atomic replace.

    On any failure before the replace, the existing file is left untouched and no
    half-written file remains.
    """
    if path is None:
        if module is None:
            raise ValueError("either path or module must be provided")
        path = config.module_fact_path(module)
    path.parent.mkdir(parents=True, exist_ok=True)

    # Serialize and validate BEFORE touching the destination.
    text = json.dumps(module_dict, ensure_ascii=False, indent=2, sort_keys=True)
    json.loads(text)  # guard against silently corrupt output

    fd, tmp_name = tempfile.mkstemp(prefix=".%s." % path.name, suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)  # atomic on POSIX
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return path
