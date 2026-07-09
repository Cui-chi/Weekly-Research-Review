#!/usr/bin/env python3
"""Minimal local static server for the WIR page (development convenience only).

Usage: python3 wir/web/serve.py [port]
Serves only local files; the page itself performs no remote requests.

On startup this does one lightweight, bounded gap check per module (no
blocking wait): if there's a data gap AND the network is currently up, it
fires a detached background CATCH_UP job and moves on immediately. It never
runs the check itself more than once, and never blocks page serving.
"""
import os
import subprocess
import sys
from pathlib import Path

WEB_DIR = Path(__file__).resolve().parent
ROOT_DIR = WEB_DIR.parents[1]
sys.path.insert(0, str(ROOT_DIR))

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8742


def _quick_catch_up_check():
    """Bounded, best-effort: any failure here must never prevent the page
    from serving. Uses the same network precheck as the jobs system, so it
    shares one timeout budget (~12s) per module, not per target."""
    try:
        from wir.scripts.jobs.catch_up import needs_catch_up
        from wir.scripts.jobs.network import run_network_precheck
    except Exception as exc:
        print("[serve] 启动时补偿检查跳过（导入失败）：%s" % exc)
        return

    for module, job in (("A_SHARE", "A_SHARE_DAILY_REFRESH"),
                        ("US_EQUITY", "US_EQUITY_DAILY_REFRESH")):
        try:
            needed, reason = needs_catch_up(module)
        except Exception as exc:
            print("[serve] %s 补偿检查失败：%s" % (module, exc))
            continue
        if not needed:
            print("[serve] %s 无缺口：%s" % (module, reason))
            continue
        try:
            precheck = run_network_precheck(module=module)
        except Exception as exc:
            print("[serve] %s 网络预检查失败：%s" % (module, exc))
            continue
        if not precheck["network_available"]:
            print("[serve] %s 存在数据缺口但当前无网络，跳过自动补偿（等待任务自身重试）。" % module)
            continue
        print("[serve] %s 存在数据缺口且网络可用，后台触发 CATCH_UP..." % module)
        log_path = ROOT_DIR / "wir" / "logs" / ("serve-catchup-%s.log" % module.lower())
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(log_path, "a", encoding="utf-8") as log_file:
            subprocess.Popen(
                [sys.executable, "-m", "wir.scripts.jobs.run", "--job", job, "--trigger", "CATCH_UP"],
                cwd=str(ROOT_DIR), stdout=log_file, stderr=log_file,
                start_new_session=True,
            )


if __name__ == "__main__":
    _quick_catch_up_check()

    import http.server

    class Handler(http.server.SimpleHTTPRequestHandler):
        def translate_path(self, path):
            path = http.server.SimpleHTTPRequestHandler.translate_path(self, path)
            relpath = os.path.relpath(path, os.getcwd())
            return str(WEB_DIR / relpath)

    os.chdir(WEB_DIR)
    server = http.server.HTTPServer(("127.0.0.1", PORT), Handler)
    print("WIR page: http://127.0.0.1:%s/" % PORT)
    print("Press Ctrl+C to stop")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped")
        server.server_close()
