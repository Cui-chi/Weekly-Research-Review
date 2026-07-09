from __future__ import annotations

import re
import unittest
from pathlib import Path


WEB_DIR = Path(__file__).resolve().parents[2] / "wir" / "web"

REMOTE_QUOTE_HOSTS = [
    "eastmoney.com", "yahoo.com", "sse.com.cn", "szse.cn",
    "csindex.com.cn", "danjuanfunds.com",
]


class FrontendStaticTests(unittest.TestCase):
    """页面静态约束：可加载、结构完整、不发起远程行情请求、缺失不显示0。"""

    def test_page_files_exist(self):
        for rel in ("index.html", "assets/app.js", "assets/style.css"):
            self.assertTrue((WEB_DIR / rel).exists(), "%s missing" % rel)

    def test_no_remote_quote_requests(self):
        # 页面与脚本中不得出现任何远程行情主机；数据只来自本地生成文件。
        for rel in ("index.html", "assets/app.js", "assets/style.css"):
            text = (WEB_DIR / rel).read_text(encoding="utf-8")
            for host in REMOTE_QUOTE_HOSTS:
                self.assertNotIn(host, text, "%s references remote host %s" % (rel, host))
            self.assertNotIn("fetch(", text.replace("window.WIR_DATA", ""),
                             "%s must not fetch; data is embedded via wir_data.js" % rel)
            self.assertNotIn("XMLHttpRequest", text)

    def test_index_references_local_assets_only(self):
        html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
        for src in re.findall(r'(?:src|href)="([^"]+)"', html):
            self.assertFalse(src.startswith("http"), "non-local asset: %s" % src)

    def test_boot_error_shown_without_data(self):
        # 数据未生成时页面不可白屏：HTML自带引导错误卡片，JS仅在有数据时替换。
        html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
        self.assertIn("数据未加载", html)
        js = (WEB_DIR / "assets" / "app.js").read_text(encoding="utf-8")
        self.assertIn("if (!window.WIR_DATA) return", js)

    def test_render_wrapped_in_try_catch(self):
        js = (WEB_DIR / "assets" / "app.js").read_text(encoding="utf-8")
        self.assertIn("try {", js)
        self.assertIn("页面渲染失败", js)

    def test_status_labels_defined(self):
        js = (WEB_DIR / "assets" / "app.js").read_text(encoding="utf-8")
        for label in ("暂未接入", "数据缺失", "数据过期", "校验失败", "周次冲突", "历史归档"):
            self.assertIn(label, js)

    def test_missing_values_render_placeholder_not_zero(self):
        js = (WEB_DIR / "assets" / "app.js").read_text(encoding="utf-8")
        # 所有数值格式化函数在缺失时返回 null，由 orMissing 渲染占位标签。
        self.assertIn('if (!isNum(v)) return null', js)
        self.assertIn("orMissing", js)

    def test_generated_data_embeds_window_global(self):
        data_js = WEB_DIR / "data" / "wir_data.js"
        if data_js.exists():
            self.assertTrue(data_js.read_text(encoding="utf-8").startswith("window.WIR_DATA = "))

    def test_module_switch_is_local_only(self):
        js = (WEB_DIR / "assets" / "app.js").read_text(encoding="utf-8")
        self.assertIn("module-tabs", js)
        self.assertIn('data-module', js)
        # 切换模块重置周次，A股与美股历史互不混排
        self.assertIn('state.week = "__current__"', js)

    def test_us_sections_defined(self):
        js = (WEB_DIR / "assets" / "app.js").read_text(encoding="utf-8")
        for anchor in ("renderYields", "renderMarketIndicators", "美元与波动率",
                       "非DXY", "bp", "美股"):
            self.assertIn(anchor, js)

    def test_yield_headline_is_basis_points_not_percent_return(self):
        js = (WEB_DIR / "assets" / "app.js").read_text(encoding="utf-8")
        self.assertIn("weekly_change_basis_points", js)
        self.assertIn("个百分点", js)


if __name__ == "__main__":
    unittest.main()
