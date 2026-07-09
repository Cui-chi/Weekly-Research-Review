from __future__ import annotations

from datetime import timedelta

from . import config
from .http_client import get_json
from .parsers import NoTradingData, _clean_label, parse_sse_stock_amount, parse_szse_stock_amount
from .time_utils import isoformat_shanghai, now_shanghai


def _recent_business_days(limit=12):
    today = now_shanghai().date()
    days = []
    d = today
    while len(days) < limit:
        if d.weekday() < 5:
            days.append(d.strftime("%Y-%m-%d"))
        d -= timedelta(days=1)
    return days


def _probe_sse():
    headers = {"User-Agent": "Mozilla/5.0", "Referer": config.SSE_REFERER}
    for iso in _recent_business_days():
        params = {
            "sqlId": config.SSE_SQL_ID,
            "PRODUCT_CODE": "01,02,03,11,17",
            "type": "inParams",
            "SEARCH_DATE": iso,
        }
        try:
            request_url, status, payload = get_json(config.SSE_URL, params, headers=headers)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        result = payload.get("result") or []
        if status == 200 and result:
            breakdown = {str(r.get("PRODUCT_CODE")): r.get("TRADE_AMT") for r in result}
            stock_amount_cny = parse_sse_stock_amount(
                {"result": [r for r in result if str(r.get("PRODUCT_CODE")) == config.SSE_STOCK_PRODUCT_CODE]}
            )
            return {
                "ok": True,
                "request_url": request_url,
                "params": params,
                "observation_date": iso,
                "http_status": status,
                "breakdown_yi": breakdown,
                "stock_amount_cny": stock_amount_cny,
                "stock_amount_yi": stock_amount_cny / config.YI_TO_CNY,
            }
    return {"ok": False, "error": "no trading data in recent business days"}


def _probe_szse():
    headers = {"User-Agent": "Mozilla/5.0", "Referer": config.SZSE_REFERER}
    for iso in _recent_business_days():
        params = {
            "SHOWTYPE": "JSON",
            "CATALOGID": config.SZSE_CATALOG_ID,
            "TABKEY": config.SZSE_TAB_KEY,
            "txtQueryDate": iso,
            "random": "0.1",
        }
        try:
            request_url, status, payload = get_json(config.SZSE_URL, params, headers=headers)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        rows = []
        for tab in payload if isinstance(payload, list) else []:
            rows.extend(tab.get("data") or [])
        if status == 200 and rows:
            try:
                stock_amount_cny = parse_szse_stock_amount(payload)
            except NoTradingData:
                continue
            categories = [(_clean_label(r.get("lbmc")), r.get("cjje")) for r in rows]
            return {
                "ok": True,
                "request_url": request_url,
                "params": params,
                "observation_date": iso,
                "http_status": status,
                "categories": categories,
                "stock_amount_cny": stock_amount_cny,
                "stock_amount_yi": stock_amount_cny / config.YI_TO_CNY,
            }
    return {"ok": False, "error": "no trading data in recent business days"}


def _md_table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(lines)


def run_source_validation(path=config.SOURCE_VALIDATION_MD):
    sse = _probe_sse()
    szse = _probe_szse()
    sse_verdict = "PASS" if sse.get("ok") else "FAIL"
    szse_verdict = "PASS" if szse.get("ok") else "FAIL"
    if sse_verdict == "PASS" and szse_verdict == "PASS":
        overall = "PASS"
    elif sse_verdict == "FAIL" and szse_verdict == "FAIL":
        overall = "FAIL"
    else:
        overall = "FAIL"  # either market's caliber unconfirmed blocks the fact layer

    lines = []
    lines.append("# A股全市场成交额 数据源验证报告")
    lines.append("")
    lines.append("- 生成时间：%s" % isoformat_shanghai())
    lines.append("- 口径定义：沪市股票成交额 + 深市股票成交额（不含北交所/港股通/基金/ETF/债券/可转债/回购/期权）")
    lines.append("- 内部存储单位：人民币元（原始单位亿元，转换系数 1亿元 = 100,000,000元）")
    lines.append("")

    # ---- SSE ----
    lines.append("## 一、沪市候选源（主生产源 = 官方核验源）")
    lines.append("")
    lines.append("- 数据源：上海证券交易所「每日股票情况」官方接口")
    lines.append("- 请求地址：`%s`" % config.SSE_URL)
    lines.append("- 请求参数：`sqlId=%s`，`PRODUCT_CODE=01,02,03,11,17`，`SEARCH_DATE=<日期>`" % config.SSE_SQL_ID)
    if sse.get("ok"):
        lines.append("- 实测请求：`%s`" % sse["request_url"])
        lines.append("- 最新可取日期：%s（HTTP %s）" % (sse["observation_date"], sse["http_status"]))
        lines.append("- 字段定义：`TRADE_AMT` = 当日成交金额（原始单位：亿元）；`PRODUCT_CODE` 区分证券品种")
        b = sse["breakdown_yi"]
        lines.append("")
        lines.append("按 PRODUCT_CODE 拆分（单位：亿元）：")
        lines.append("")
        lines.append(_md_table(
            ["PRODUCT_CODE", "含义", "TRADE_AMT(亿元)"],
            [
                ["01", "主板A股", b.get("01")],
                ["02", "主板B股", b.get("02")],
                ["03", "科创板", b.get("03")],
                ["11", "其它(存托凭证等,不计入股票合计)", b.get("11")],
                ["17", "股票合计(A+B+科创板)", b.get("17")],
            ],
        ))
        lines.append("")
        lines.append("- 采用字段：`PRODUCT_CODE=17`（股票合计），实测 %.2f亿元 = %d元"
                     % (sse["stock_amount_yi"], int(sse["stock_amount_cny"])))
        lines.append("- 是否只包含股票：是（交易所官方「股票」聚合，不含基金/债券/回购）")
        lines.append("- 是否包含科创板：是（PRODUCT_CODE=03 计入 17）")
        lines.append("- 是否包含创业板：否（创业板属深市）")
        lines.append("- 是否包含B股：是（PRODUCT_CODE=02，占比极小）")
        lines.append("- 是否包含ETF/基金/债券：否")
        lines.append("- 是否支持历史日期：是（SEARCH_DATE 任意交易日）")
        lines.append("- 单位：亿元（明确）")
        lines.append("- **结论：PASS**")
    else:
        lines.append("- 实测失败：%s" % sse.get("error"))
        lines.append("- **结论：FAIL**")
    lines.append("")

    # ---- SZSE ----
    lines.append("## 二、深市候选源（主生产源 = 官方核验源）")
    lines.append("")
    lines.append("- 数据源：深圳证券交易所「市场总貌 - 证券类别统计」官方报表")
    lines.append("- 请求地址：`%s`" % config.SZSE_URL)
    lines.append("- 请求参数：`SHOWTYPE=JSON`，`CATALOGID=%s`，`TABKEY=%s`，`txtQueryDate=<日期>`"
                 % (config.SZSE_CATALOG_ID, config.SZSE_TAB_KEY))
    if szse.get("ok"):
        lines.append("- 实测请求：`%s`" % szse["request_url"])
        lines.append("- 最新可取日期：%s（HTTP %s）" % (szse["observation_date"], szse["http_status"]))
        lines.append("- 字段定义：`lbmc` = 证券类别，`cjje` = 成交金额（原始单位：亿元）")
        lines.append("")
        lines.append("证券类别统计（单位：亿元）：")
        lines.append("")
        lines.append(_md_table(["证券类别 lbmc", "成交金额 cjje(亿元)"],
                               [[label, amt] for label, amt in szse["categories"]]))
        lines.append("")
        lines.append("- 采用字段：顶层 `lbmc=='股票'`，实测 %.2f亿元 = %d元"
                     % (szse["stock_amount_yi"], int(szse["stock_amount_cny"])))
        lines.append("- 是否只包含股票：是（顶层「股票」= 主板A+主板B+创业板A；基金/ETF/债券/期权为独立顶层行，均不计入）")
        lines.append("- 是否包含创业板：是（创业板A股计入「股票」）")
        lines.append("- 是否包含科创板：否（科创板属沪市）")
        lines.append("- 是否包含B股：是（主板B股，占比极小）")
        lines.append("- 是否包含ETF/基金/债券：否（为独立类别行）")
        lines.append("- 是否支持历史日期：是（txtQueryDate 任意交易日）")
        lines.append("- 单位：亿元（明确）")
        lines.append("- **结论：PASS**")
    else:
        lines.append("- 实测失败：%s" % szse.get("error"))
        lines.append("- **结论：FAIL**")
    lines.append("")

    # ---- backup / overall ----
    lines.append("## 三、备用/校验源")
    lines.append("")
    lines.append("两市成交额均直接取自各自交易所官方统计（最高权威等级）。")
    lines.append("目前没有与之权威等级相当、且能同样按「股票」品种拆分沪深两市的独立第二源，")
    lines.append("因此历史校验状态标记为 `PRIMARY_ONLY`（已显式标注）。")
    lines.append("说明：东方财富等接口提供的是指数成交额或全品种成交额，不满足「按股票品种拆分」口径，故不作为交叉校验源。")
    lines.append("")
    lines.append("## 四、最终口径判断")
    lines.append("")
    lines.append("- 沪市：%s" % sse_verdict)
    lines.append("- 深市：%s" % szse_verdict)
    lines.append("- **总体结论：%s**" % overall)

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"overall": overall, "sse": sse, "szse": szse, "path": str(path)}
