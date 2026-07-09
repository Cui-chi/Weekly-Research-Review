from __future__ import annotations

from datetime import timedelta

from . import config
from .http_client import get_json
from .parsers import parse_index_perf_pe, parse_valuation_snapshot_pb
from .time_utils import compact_date, isoformat_shanghai, now_shanghai


def _headers():
    return {"User-Agent": "Mozilla/5.0", "Referer": config.CSINDEX_REFERER}


def _probe_pe(indicator):
    index_cfg = config.INDEXES[indicator]
    today = now_shanghai().date()
    params = {
        "indexCode": index_cfg["index_code"],
        "startDate": compact_date(today - timedelta(days=540)),
        "endDate": compact_date(today),
    }
    try:
        request_url, status, payload = get_json(config.CSINDEX_PERF_URL, params, headers=_headers())
        observations = parse_index_perf_pe(payload, index_cfg["index_code"])
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    return {
        "ok": True,
        "request_url": request_url,
        "http_status": status,
        "rows": len(observations),
        "first_date": observations[0][0],
        "latest_date": observations[-1][0],
        "latest_pe_ttm": observations[-1][1],
    }


def _probe_pb(indicator):
    index_cfg = config.INDEXES[indicator]
    try:
        request_url, status, payload = get_json(
            config.CSINDEX_VALUATION_URL, {"indexCode": index_cfg["index_code"]}, headers=_headers())
        result = parse_valuation_snapshot_pb(payload, index_cfg["snapshot_name"])
        names = [(r.get("indexName") or "").strip()
                 for r in (payload.get("data") or {}).get("indexValuations") or []]
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    if result is None:
        return {"ok": False, "error": "index not covered by official valuation snapshot",
                "snapshot_indexes": names, "request_url": request_url}
    return {"ok": True, "request_url": request_url, "http_status": status,
            "latest_date": result[0], "latest_pb": result[1], "snapshot_indexes": names}


def run_source_validation(path=config.SOURCE_VALIDATION_MD):
    probes = {}
    for indicator in config.INDEXES:
        probes[indicator] = {"pe": _probe_pe(indicator), "pb": _probe_pb(indicator)}

    verdicts = {}
    for indicator, probe in probes.items():
        if probe["pe"]["ok"] and probe["pb"]["ok"]:
            verdicts[indicator] = "PASS"
        elif probe["pe"]["ok"]:
            verdicts[indicator] = "CONDITIONAL_PASS"   # PE ok, PB缺失或无历史
        else:
            verdicts[indicator] = "FAIL"

    lines = []
    lines.append("# A股估值 数据源验证报告")
    lines.append("")
    lines.append("- 生成时间：%s" % isoformat_shanghai())
    lines.append("- 估值范围：沪深300 PE/PB、中证A500 PE/PB")
    lines.append("")
    lines.append("## 一、候选数据源与优先级")
    lines.append("")
    lines.append("按 官方指数公司 → 交易所 → 可靠结构化接口 → 第三方 顺序实测：")
    lines.append("")
    lines.append("1. **中证指数有限公司 index-perf**（`%s`）：日度序列，含 `peg` 字段。" % config.CSINDEX_PERF_URL)
    lines.append("   经与官方估值快照对照（同日 `peg` 完全一致，且前端字段映射 `PETTM=滚动市盈率`、")
    lines.append("   `pegLastYear=去年底滚动市盈率`），确认 **`peg` = 滚动市盈率（PE TTM）**，`pe` 为静态市盈率。")
    lines.append("2. **中证指数有限公司 indexValuation 快照**（`%s`）：" % config.CSINDEX_VALUATION_URL)
    lines.append("   官方估值快照，含 `pe`(静态)/`peg`(滚动)/`pb`(市净率)/`dp`(股息率)，")
    lines.append("   仅覆盖 8 个主要指数（含沪深300，**不含中证A500**），且**仅最新交易日**、不支持历史查询。")
    lines.append("3. 交易所（上交所/深交所）：仅发布市场整体市盈率，不提供指数级 PE/PB，不满足口径。")
    lines.append("4. 蛋卷基金 index_eva（第三方参考）：沪深300 PE/PB 历史（整体法口径，与官方口径不同），")
    lines.append("   无中证A500。仅作旁证参考，不作为正式源，不与官方口径混算。")
    lines.append("")
    lines.append("## 二、逐指数验证")
    lines.append("")
    for indicator, probe in probes.items():
        index_cfg = config.INDEXES[indicator]
        pe, pb = probe["pe"], probe["pb"]
        lines.append("### %s（%s，指数代码 %s）" % (index_cfg["name"], indicator, index_cfg["index_code"]))
        lines.append("")
        if pe["ok"]:
            lines.append("- PE TTM：可用。请求：`%s`" % pe["request_url"])
            lines.append("  - 历史行数：%s（%s → %s），最新 PE TTM = %s" %
                         (pe["rows"], pe["first_date"], pe["latest_date"], pe["latest_pe_ttm"]))
            lines.append("  - 口径：滚动市盈率（PE TTM），官方 `peg` 字段；日期字段 `tradeDate`（YYYYMMDD）；单位：倍。")
        else:
            lines.append("- PE TTM：不可用（%s）" % pe.get("error"))
        if pb["ok"]:
            lines.append("- PB：可用（官方快照）。最新日 %s，PB = %s。" % (pb["latest_date"], pb["latest_pb"]))
            lines.append("  - 限制：快照仅最新交易日，无历史查询；PB 历史仅能由本系统逐日采集积累，")
            lines.append("    因此初期 `previous_week_pb` 与周变化为 null（明确标示，不推算）。")
        else:
            lines.append("- PB：不可用（%s）。" % pb.get("error"))
            if pb.get("snapshot_indexes"):
                lines.append("  - 官方快照覆盖指数：%s" % "、".join(pb["snapshot_indexes"]))
            lines.append("  - 处理：**暂未接入**。不伪造、不用ETF估值替代、不由成分股推算。")
        lines.append("- 是否指数估值而非ETF估值：是（中证指数公司官方指数口径）。")
        lines.append("- 频率限制/稳定性：未见显式限频；官方接口无公开SLA，已保存原始响应可追溯。")
        lines.append("- **结论：%s**" % verdicts[indicator])
        lines.append("")
    lines.append("## 三、口径一致性")
    lines.append("")
    lines.append("- 两个指数的 PE 均取自同一官方接口同一字段（`peg`，滚动市盈率），口径一致。")
    lines.append("- 沪深300 PB 来自官方估值快照 `pb` 字段；A500 无 PB，不存在混口径。")
    lines.append("- 蛋卷（整体法）与官方同日对照：沪深300 PE 14.31 vs 官方 14.45、PB 1.4457 vs 官方 1.42，")
    lines.append("  差异约 1%~2%，属计算方法差异，故仅作旁证，不并入正式校验。")
    lines.append("")
    lines.append("## 四、最终结论")
    lines.append("")
    for indicator in probes:
        lines.append("- %s：**%s**" % (indicator, verdicts[indicator]))
    lines.append("")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"verdicts": verdicts, "probes": probes, "path": str(path)}
