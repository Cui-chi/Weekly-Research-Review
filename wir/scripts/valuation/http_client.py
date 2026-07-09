from __future__ import annotations

import json
import ssl
from urllib import parse, request


def _ssl_context():
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx


def get_json(url, params, headers=None, timeout=25):
    query = parse.urlencode(params)
    request_url = url + "?" + query if query else url
    req = request.Request(request_url, headers=headers or {"User-Agent": "Mozilla/5.0"})
    with request.urlopen(req, timeout=timeout, context=_ssl_context()) as response:
        status = response.getcode()
        text = response.read().decode("utf-8", "ignore")
    try:
        parsed = json.loads(text)
    except Exception as exc:
        raise ValueError("JSON parsing failed for %s: %s" % (request_url, exc))
    return request_url, status, parsed
