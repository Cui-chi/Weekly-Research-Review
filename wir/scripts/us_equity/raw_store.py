from __future__ import annotations

import hashlib
import json

from . import config
from .time_utils import isoformat_shanghai, now_shanghai


def save_raw(indicator, source, request_url, request_params, http_status, raw_payload,
             observation_date=None):
    """Persist the untouched remote payload with full request provenance."""
    directory = config.RAW_DIR / source
    directory.mkdir(parents=True, exist_ok=True)
    body = raw_payload if isinstance(raw_payload, str) else json.dumps(raw_payload, ensure_ascii=False)
    record = {
        "source": source,
        "request_url": request_url,
        "request_params": request_params or {},
        "indicator": indicator,
        "observation_date": observation_date,
        "fetched_at": isoformat_shanghai(),
        "http_status": http_status,
        "response_hash": hashlib.sha256(body.encode("utf-8")).hexdigest(),
        "raw_payload": raw_payload,
    }
    stamp = now_shanghai().strftime("%Y%m%dT%H%M%S")
    path = directory / ("%s_%s.json" % (indicator, stamp))
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
