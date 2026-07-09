from __future__ import annotations

import hashlib
import json

from .config import RAW_DIR


def save_raw_response(indicator, source, request_url, request_params, http_status, fetched_at, payload):
    target_dir = RAW_DIR / indicator
    target_dir.mkdir(parents=True, exist_ok=True)
    payload_text = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    response_hash = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()
    record = {
        "indicator": indicator,
        "source": source,
        "request_url": request_url,
        "request_params": request_params,
        "http_status": http_status,
        "fetched_at": fetched_at,
        "response_hash": response_hash,
        "raw_payload": payload,
    }
    path = target_dir / ("%s_%s.json" % (source, fetched_at[:10]))
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return path, response_hash

