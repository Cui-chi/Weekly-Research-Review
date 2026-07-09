from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import config


_MARKET_DIRS = {
    "sse": config.RAW_SSE_DIR,
    "szse": config.RAW_SZSE_DIR,
}


def save_raw_response(
    market,
    source,
    request_url,
    request_params,
    observation_date,
    original_unit,
    fetched_at,
    http_status,
    raw_payload,
):
    directory = _MARKET_DIRS[market]
    directory.mkdir(parents=True, exist_ok=True)
    payload_text = json.dumps(raw_payload, ensure_ascii=False, sort_keys=True)
    response_hash = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()
    record = {
        "source": source,
        "request_url": request_url,
        "request_params": request_params,
        "observation_date": observation_date,
        "original_unit": original_unit,
        "fetched_at": fetched_at,
        "http_status": http_status,
        "response_hash": response_hash,
        "raw_payload": raw_payload,
    }
    filename = "%s_%s.json" % (market, observation_date)
    path = Path(directory) / filename
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return path, response_hash
