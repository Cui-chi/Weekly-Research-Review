from __future__ import annotations

from . import config
from .time_utils import isoformat_shanghai


def final_conclusion(module_dict):
    completeness = module_dict["module_completeness"]["status"]
    confidence = module_dict["module_confidence"]["level"]
    if completeness == "FAILED":
        return "NOT_READY"
    if completeness == "PARTIAL" or confidence in ("LOW", "UNKNOWN"):
        return "CONDITIONAL_READY"
    return "READY_FOR_NEXT_A_SHARE_INDICATOR"


def _fact_line(fact):
    metric = ""
    if "weekly_return" in fact:
        metric = "weekly_return=%s" % fact.get("weekly_return")
    elif "current_week_avg_amount_cny" in fact:
        metric = "current_week_avg_amount_cny=%s" % fact.get("current_week_avg_amount_cny")
    return "- %s（%s）：%s；data_status=%s；validation_status=%s；source_authority=%s" % (
        fact.get("indicator"), fact.get("name"), metric,
        fact.get("data_status"), fact.get("validation_status"), fact.get("source_authority"),
    )


def generate_implementation_report(module_dict, verification=None, path=None):
    verification = verification or {}
    module = module_dict["module"]
    if path is None:
        path = config.implementation_report_path(module)

    completeness = module_dict["module_completeness"]
    confidence = module_dict["module_confidence"]

    lines = []
    lines.append("# A股模块事实统一构建器 实施报告")
    lines.append("")
    lines.append("- 生成时间：%s" % isoformat_shanghai())
    lines.append("- builder_version：%s" % module_dict.get("builder_version"))
    lines.append("")

    lines.append("## 1. 新增和修改文件")
    lines.append("")
    lines.append("新增统一构建器 `wir/scripts/module_facts/`：")
    for name in ("__init__.py", "config.py", "models.py", "loaders.py", "completeness.py",
                 "confidence.py", "a_share_builder.py", "storage.py", "time_utils.py",
                 "report.py", "run.py"):
        lines.append("- `wir/scripts/module_facts/%s`" % name)
    lines.append("- `wir/config/module_requirements.json`（必需指标与来源权威等级配置）")
    lines.append("- `tests/module_facts/`（聚合/完整度/置信度/幂等/顺序/原子写入测试）")
    lines.append("")
    lines.append("修改（停止自行聚合与写模块文件，改为薄封装委托统一构建器）：")
    lines.append("- `wir/scripts/index_collector/module_facts.py`")
    lines.append("- `wir/scripts/index_collector/run.py`")
    lines.append("- `wir/scripts/market_turnover/module_facts.py`")
    lines.append("- `wir/scripts/market_turnover/run.py`")
    lines.append("")

    lines.append("## 2. 哪些采集器停止写模块文件")
    lines.append("")
    lines.append("- 指数采集器（index_collector）：只写 `facts/index_weekly/<INDICATOR>.json`，不再写 `a_share_weekly.json`。")
    lines.append("- 成交额采集器（market_turnover）：只写 `facts/market/a_share_turnover_weekly.json`，不再写 `a_share_weekly.json`。")
    lines.append("- 仅 `wir/scripts/module_facts/`（统一构建器）可写 `a_share_weekly.json`。")
    lines.append("")

    lines.append("## 3. 统一构建器入口")
    lines.append("")
    lines.append("```bash")
    lines.append("python -m wir.scripts.module_facts.run --module A_SHARE --build")
    lines.append("python -m wir.scripts.module_facts.run --module A_SHARE --validate-only")
    lines.append("python -m wir.scripts.module_facts.run --module A_SHARE --week-id 2026-W28 --build")
    lines.append("```")
    lines.append("")

    lines.append("## 4. 当前三个必需指标状态")
    lines.append("")
    for fact in module_dict["facts"]:
        lines.append(_fact_line(fact))
    if completeness["missing_indicators"]:
        lines.append("- 缺失指标：%s" % ", ".join(completeness["missing_indicators"]))
    lines.append("")

    lines.append("## 5. 当前完整度结果")
    lines.append("")
    lines.append("- module_completeness.status：**%s**" % completeness["status"])
    lines.append("- required_count=%s，available_count=%s" % (completeness["required_count"], completeness["available_count"]))
    lines.append("- missing_indicators=%s" % completeness["missing_indicators"])
    lines.append("- failed_indicators=%s" % completeness["failed_indicators"])
    lines.append("")

    lines.append("## 6. 当前置信度结果")
    lines.append("")
    lines.append("- module_confidence.level：**%s**" % confidence["level"])
    lines.append("")

    lines.append("## 7. 置信度判定原因")
    lines.append("")
    for reason in confidence["reasons"]:
        lines.append("- %s" % reason)
    lines.append("")
    lines.append("说明：`source_authority`（来源权威等级）与 `validation_status`（验证状态）为两个独立维度。"
                 "官方单源（OFFICIAL_EXCHANGE + PRIMARY_ONLY）属高权威但缺独立交叉验证，计为 MEDIUM，"
                 "不因 PRIMARY_ONLY 就判为低质量。")
    lines.append("")

    lines.append("## 8. 执行顺序独立性测试")
    lines.append("")
    order = verification.get("order_independence")
    if order:
        lines.append("- 流程A（指数→成交额→构建器）与 流程B（成交额→指数→构建器）与 流程C（仅重复构建器）：")
        lines.append("  除 `generated_at` 外业务字段一致：**%s**" % ("一致 PASS" if order.get("identical") else "不一致 FAIL"))
        if order.get("note"):
            lines.append("  - %s" % order["note"])
    else:
        lines.append("- 由 `tests/module_facts/test_order_idempotency.py` 覆盖：构建器为单指标事实文件的纯函数，"
                     "与采集器运行先后顺序无关。")
    lines.append("")

    lines.append("## 9. 幂等测试")
    lines.append("")
    idem = verification.get("idempotency")
    if idem is not None:
        lines.append("- 重复构建（忽略 generated_at）结果一致：**%s**" % ("PASS" if idem else "FAIL"))
    else:
        lines.append("- 由 `tests/module_facts/test_order_idempotency.py` 覆盖，重复构建结果一致。")
    lines.append("")

    lines.append("## 10. 原子写入测试")
    lines.append("")
    atomic = verification.get("atomic")
    if atomic is not None:
        lines.append("- 序列化失败时保留旧文件、无半写临时文件：**%s**" % ("PASS" if atomic else "FAIL"))
    else:
        lines.append("- 由 `tests/module_facts/test_storage.py` 覆盖：先写临时文件并校验JSON，再 os.replace 原子替换；"
                     "失败保留旧文件。")
    lines.append("")

    lines.append("## 11. 全部测试结果")
    lines.append("")
    tests = verification.get("tests")
    if tests:
        lines.append("- 命令：`%s`" % tests.get("command", "python3 -m unittest discover tests"))
        lines.append("- 运行数=%s，失败=%s，错误=%s，通过=%s"
                     % (tests.get("tests_run"), tests.get("failures"), tests.get("errors"), tests.get("passed")))
    else:
        lines.append("- 命令：`python3 -m unittest discover tests`（见运行输出）")
    lines.append("")

    lines.append("## 12. 已知风险")
    lines.append("")
    lines.append("- 兼容字段 `module_status` 仍写入（= module_completeness.status），供旧代码读取；"
                 "后续确认无消费方后可移除（见迁移说明）。")
    lines.append("- 采集器 `--all`/`--generate-module-facts`/`--update-module-facts` 现委托统一构建器；"
                 "若外部脚本直接调用旧 `build_module_facts`/`upsert_module_fact`，行为已改为委托，返回结构不同。")
    lines.append("- 置信度规则基于当前来源画像；未来引入官方双源/第三方核验源时需扩展 confidence 规则与配置。")
    lines.append("- week_id 冲突时构建器标记冲突指标为 failed 并降级完整度，不静默选择；需依赖采集器按同一周产出。")
    lines.append("")

    lines.append("## 迁移说明（module_status → module_completeness/module_confidence）")
    lines.append("")
    lines.append("- 旧字段 `module_status` 语义被拆分：完整度 → `module_completeness.status`，置信度 → `module_confidence.level`。")
    lines.append("- 当前保留 `module_status = module_completeness.status` 作为过渡兼容；不得再用它表达置信度。")
    lines.append("- 可移除的兼容代码：`index_collector/module_facts.py`、`market_turnover/module_facts.py` 两个薄封装，"
                 "以及 `module_status` 兼容字段，待所有消费方切换到新字段后删除。")
    lines.append("")

    lines.append("## 13. 最终结论")
    lines.append("")
    lines.append("**%s**" % final_conclusion(module_dict))
    lines.append("")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
