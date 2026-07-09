"""Adapter that turns module facts + archives into a stable page ViewModel.

The page depends only on this ViewModel shape, so small changes to the
underlying fact schemas do not require a page rewrite. Strictly read-only over
local JSON: no remote requests, no recomputation of market data, and missing
values stay None (never 0).
"""
from __future__ import annotations

import json
from pathlib import Path

from wir.scripts.module_facts import config as mf_config
from wir.scripts.module_facts.archive import _FILENAME_RE, archive_dir
from wir.scripts.module_facts.time_utils import isoformat_shanghai
from wir.scripts.jobs.config import LATEST_JSON, SUMMARIES_DIR
from wir.scripts.jobs.execution_store import list_executions, safe_load_json
from wir.scripts.jobs.time_utils import week_id_for


WEB_DIR = Path(__file__).resolve().parents[1]
WEB_DATA_DIR = WEB_DIR / "data"
WEB_DATA_JSON = WEB_DATA_DIR / "wir_data.json"
WEB_DATA_JS = WEB_DATA_DIR / "wir_data.js"


def _fact_common(fact):
    return {
        "indicator": fact.get("indicator"),
        "name": fact.get("name"),
        "partial_week": fact.get("partial_week"),
        "data_status": fact.get("data_status"),
        "validation_status": fact.get("validation_status"),
        "source_authority": fact.get("source_authority"),
        "week_id_conflict": bool(fact.get("week_id_conflict")),
    }


def build_viewmodel(module_dict):
    """Map one module fact dict onto the page ViewModel. Pure and read-only."""
    completeness = module_dict.get("module_completeness") or {}
    confidence = module_dict.get("module_confidence") or {}
    period = module_dict.get("period") or {}
    facts = module_dict.get("facts") or []

    indices = []
    turnover = None
    valuations = []
    yields = []
    market_indicators = []
    for fact in facts:
        ftype = fact.get("type")
        if ftype == "yield":
            item = _fact_common(fact)
            item.update({
                "latest_value_percent": fact.get("latest_value_percent"),
                "previous_week_value_percent": fact.get("previous_week_value_percent"),
                "previous_week_observation_date": fact.get("previous_week_observation_date"),
                "weekly_change_percentage_points": fact.get("weekly_change_percentage_points"),
                "weekly_change_basis_points": fact.get("weekly_change_basis_points"),
                "latest_observation_date": fact.get("latest_observation_date"),
            })
            yields.append(item)
        elif ftype == "market_indicator":
            item = _fact_common(fact)
            item.update({
                "latest_value": fact.get("latest_value"),
                "previous_week_value": fact.get("previous_week_value"),
                "previous_week_observation_date": fact.get("previous_week_observation_date"),
                "weekly_change": fact.get("weekly_change"),
                "weekly_return": fact.get("weekly_return"),
                "latest_observation_date": fact.get("latest_observation_date"),
                "caliber": fact.get("caliber"),
                "caliber_note": fact.get("caliber_note"),
            })
            market_indicators.append(item)
        elif ftype == "index_return":
            item = _fact_common(fact)
            item["weekly_return"] = fact.get("weekly_return")
            item["latest_trade_date"] = fact.get("current_week_last_trade_date")
            indices.append(item)
        elif ftype == "market_turnover":
            turnover = _fact_common(fact)
            turnover.update({
                "current_week_avg_amount_cny": fact.get("current_week_avg_amount_cny"),
                "previous_week_avg_amount_cny": fact.get("previous_week_avg_amount_cny"),
                "wow_change": fact.get("wow_change"),
                "rolling_20d_avg_amount_cny": fact.get("rolling_20d_avg_amount_cny"),
                "vs_20d_avg": fact.get("vs_20d_avg"),
                "current_week_trade_days": fact.get("current_week_trade_days"),
                "latest_trade_date": fact.get("latest_trade_date"),
            })
        elif ftype == "valuation":
            item = _fact_common(fact)
            item.update({
                "index_indicator": fact.get("index_indicator"),
                "pe_ttm": fact.get("pe_ttm"),
                "pb": fact.get("pb"),
                "previous_week_pe_ttm": fact.get("previous_week_pe_ttm"),
                "previous_week_pb": fact.get("previous_week_pb"),
                "pe_weekly_change": fact.get("pe_weekly_change"),
                "pb_weekly_change": fact.get("pb_weekly_change"),
                "pb_status": fact.get("pb_status"),
                "latest_observation_date": fact.get("latest_observation_date"),
            })
            valuations.append(item)

    data_cutoff_dates = [f.get("latest_trade_date") or f.get("latest_observation_date")
                         or f.get("current_week_last_trade_date") for f in facts]
    data_cutoff_dates = [d for d in data_cutoff_dates if d]

    return {
        "module": {
            "module": module_dict.get("module"),
            "week_id": module_dict.get("week_id"),
            "period_start": period.get("start"),
            "period_end": period.get("end"),
            "partial_week": module_dict.get("partial_week"),
            "completeness_status": completeness.get("status"),
            "confidence_level": confidence.get("level"),
            "generated_at": module_dict.get("generated_at"),
            "builder_version": module_dict.get("builder_version"),
            "data_cutoff": max(data_cutoff_dates) if data_cutoff_dates else None,
        },
        "indices": indices,
        "turnover": turnover,
        "valuations": valuations,
        "yields": yields,
        "market_indicators": market_indicators,
        "data_quality": {
            "completeness": completeness,
            "confidence": confidence,
            "indicators": [
                {
                    "indicator": f.get("indicator"),
                    "name": f.get("name"),
                    "type": f.get("type"),
                    "data_status": f.get("data_status"),
                    "validation_status": f.get("validation_status"),
                    "source_authority": f.get("source_authority"),
                    "week_id_conflict": bool(f.get("week_id_conflict")),
                }
                for f in facts
            ],
        },
    }


def _load_current(module):
    path = mf_config.module_fact_path(module)
    if not path.exists():
        return {"ok": False, "error": "模块事实文件不存在：%s" % path.name, "viewmodel": None}
    try:
        module_dict = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"ok": False, "error": "模块事实文件JSON损坏：%s" % exc, "viewmodel": None}
    try:
        return {"ok": True, "error": None, "viewmodel": build_viewmodel(module_dict)}
    except Exception as exc:
        return {"ok": False, "error": "模块事实结构异常：%s" % exc, "viewmodel": None}


def _load_history(module):
    directory = archive_dir(module)
    entries = []
    if not directory.exists():
        return entries
    for path in sorted(directory.iterdir()):
        match = _FILENAME_RE.match(path.name)
        if not match:
            continue
        entry = {"week_id": match.group("week"), "version": int(match.group("version")),
                 "file": path.name}
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            metadata = payload["archive_metadata"]
            entry.update({
                "ok": True,
                "error": None,
                "archived_at": metadata.get("archived_at"),
                "data_cutoff": metadata.get("data_cutoff"),
                "completeness_status": metadata.get("module_completeness"),
                "confidence_level": metadata.get("module_confidence"),
                "viewmodel": build_viewmodel(payload["module_fact"]),
            })
        except Exception as exc:
            entry.update({"ok": False, "error": "归档文件损坏：%s" % exc, "viewmodel": None})
        entries.append(entry)
    # newest week / highest version first
    entries.sort(key=lambda item: (item["week_id"], item["version"]), reverse=True)
    return entries


def _execution_summary(execution):
    if not execution or execution.get("_load_error"):
        return {
            "ok": False,
            "error": execution.get("_load_error") if execution else "missing execution",
        }
    from wir.scripts.jobs.errors import friendly_message

    failed_steps = [s for s in execution.get("steps", []) if s.get("status") == "FAILED"]
    retry_info = execution.get("retry_info") or {}
    network_check = execution.get("network_check") or {}
    catch_up_info = execution.get("catch_up_info") or {}
    return {
        "ok": True,
        "execution_id": execution.get("execution_id"),
        "job_name": execution.get("job_name"),
        "trigger_type": execution.get("trigger_type"),
        "status": execution.get("status"),
        "started_at": execution.get("started_at"),
        "finished_at": execution.get("finished_at"),
        "duration_ms": execution.get("duration_ms"),
        "exit_code": execution.get("exit_code"),
        "data_result": execution.get("data_result") or {},
        "steps": execution.get("steps") or [],
        "warnings": execution.get("warnings") or [],
        "errors": execution.get("errors") or [],
        "failed_step": failed_steps[0].get("step") if failed_steps else None,
        "retry_info": retry_info,
        "network_check": network_check,
        "catch_up_info": catch_up_info,
        # 面向普通用户的友好提示：绝不把原始异常/DNS报错文本作为主提示
        "friendly_message": (friendly_message(retry_info.get("retry_reason") or network_check.get("error_code"))
                             if (retry_info.get("retry_reason") or network_check.get("error_code")) else None),
    }


def _load_automation(module="A_SHARE"):
    """Job execution state, strictly filtered to the given module's jobs."""
    from wir.scripts.jobs.config import latest_json_for

    latest_path = latest_json_for(module)
    latest = safe_load_json(latest_path) if latest_path.exists() else {}
    executions = list_executions(limit=20, job_prefix=module)
    latest_success = None
    if latest.get("latest_successful_execution_id"):
        for execution in list_executions(job_prefix=module):
            if execution.get("execution_id") == latest["latest_successful_execution_id"]:
                latest_success = execution
                break
    week = week_id_for()
    name = "%s.json" % week if module == "A_SHARE" else "%s_%s.json" % (week, module.lower())
    summary_path = SUMMARIES_DIR / name
    weekly_summary = safe_load_json(summary_path) if summary_path.exists() else {}
    return {
        "latest": latest,
        "latest_success": _execution_summary(latest_success) if latest_success else {},
        "recent_executions": [_execution_summary(item) for item in executions],
        "weekly_summary": weekly_summary,
    }


AVAILABLE_MODULES = ("A_SHARE", "US_EQUITY")
MODULE_LABELS = {"A_SHARE": "A股", "US_EQUITY": "美股"}


def build_web_data(module="A_SHARE"):
    return {
        "module_id": module,
        "module_label": MODULE_LABELS.get(module, module),
        "generated_at": isoformat_shanghai(),
        "current": _load_current(module),
        "history": _load_history(module),
        "automation": _load_automation(module),
    }


def build_full_web_data():
    """Both modules in one payload so the page switches locally, never remotely."""
    return {
        "generated_at": isoformat_shanghai(),
        "available_modules": list(AVAILABLE_MODULES),
        "module_labels": MODULE_LABELS,
        "default_module": "A_SHARE",
        "modules": {module: build_web_data(module) for module in AVAILABLE_MODULES},
    }


def write_web_data(module="A_SHARE", data=None):
    # The written page payload always contains every module; the `module`
    # argument is kept for call-site compatibility only.
    data = data or build_full_web_data()
    WEB_DATA_DIR.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
    json.loads(text)  # validate before touching files
    WEB_DATA_JSON.write_text(text, encoding="utf-8")
    # window-global variant so the page also works from file:// (no fetch/CORS).
    WEB_DATA_JS.write_text("window.WIR_DATA = %s;\n" % text, encoding="utf-8")
    return data, [WEB_DATA_JSON, WEB_DATA_JS]
