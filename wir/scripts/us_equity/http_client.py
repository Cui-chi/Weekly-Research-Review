from __future__ import annotations

import json
import ssl
from urllib import parse, request


USER_AGENT = "Mozilla/5.0 WIR US Equity Collector"
# FRED's edge blackholes urllib requests carrying unknown/browser UAs but serves
# curl-style UAs normally (verified 2026-07-09); use a curl-compatible UA there.
CURL_COMPAT_USER_AGENT = "curl/8.4.0"


def _ssl_context():
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


def get_text(url, params=None, timeout=20, user_agent=None):
    request_url = url + ("?" + parse.urlencode(params) if params else "")
    req = request.Request(
        request_url,
        headers={"User-Agent": user_agent or USER_AGENT, "Accept": "*/*"},
    )
    with request.urlopen(req, timeout=timeout, context=_ssl_context()) as response:
        status = response.getcode()
        body = response.read().decode("utf-8", "replace")
    return request_url, status, body


def get_json(url, params=None, timeout=20, user_agent=None):
    request_url, status, body = get_text(url, params=params, timeout=timeout,
                                         user_agent=user_agent)
    try:
        payload = json.loads(body)
    except Exception as exc:
        raise ValueError("response is not valid JSON (%s): %s" % (request_url, exc))
    return request_url, status, payload
