from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import config


def save_raw_response(kind, indicator, index_code, request_url, request_params,
                      observation_date, fetched_at, http_status, raw_payload):
    directory = config.RAW_DIR / kind
    directory.mkdir(parents=True, exist_ok=True)
    payload_text = json.dumps(raw_payload, ensure_ascii=False, sort_keys=True)
    response_hash = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()
    record = {
        "source": config.SOURCE_NAME,
        "request_url": request_url,
        "request_params": request_params,
        "indicator": indicator,
        "index_code": index_code,
        "observation_date": observation_date,
        "fetched_at": fetched_at,
        "http_status": http_status,
        "response_hash": response_hash,
        "raw_payload": raw_payload,
    }
    filename = "%s_%s.json" % (indicator, (observation_date or fetched_at[:10]))
    path = Path(directory) / filename
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return path, response_hash
