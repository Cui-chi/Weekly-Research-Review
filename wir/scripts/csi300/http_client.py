from __future__ import annotations

import json
import ssl
from urllib import parse, request


def _ssl_context():
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def get_json(url, params, timeout=15):
    query = parse.urlencode(params)
    request_url = url + "?" + query
    req = request.Request(
        request_url,
        headers={
            "User-Agent": "Mozilla/5.0 WIR CSI300 Collector",
            "Accept": "application/json,text/plain,*/*",
        },
    )
    with request.urlopen(req, timeout=timeout, context=_ssl_context()) as response:
        status = response.getcode()
        payload = response.read()
    try:
        parsed = json.loads(payload.decode("utf-8"))
    except Exception as exc:
        raise ValueError("JSON parsing failed for %s: %s" % (request_url, exc))
    return request_url, status, parsed

