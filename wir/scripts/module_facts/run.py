from __future__ import annotations

import argparse
import copy
import sys

from . import config
from .a_share_builder import assemble
from .report import final_conclusion, generate_implementation_report
from .storage import write_module_facts_atomic


def _business_fields(module_dict):
    clone = copy.deepcopy(module_dict)
    clone.pop("generated_at", None)
    return clone


def print_summary(module_dict, meta):
    completeness = module_dict["module_completeness"]
    confidence = module_dict["module_confidence"]
    print("模块：%s | week_id：%s | period：%s~%s"
          % (module_dict["module"], module_dict["week_id"],
             module_dict["period"]["start"], module_dict["period"]["end"]))
    print("完整度：%s（required=%s, available=%s, missing=%s, failed=%s）"
          % (completeness["status"], completeness["required_count"], completeness["available_count"],
             completeness["missing_indicators"], completeness["failed_indicators"]))
    print("置信度：%s" % confidence["level"])
    for reason in confidence["reasons"]:
        print("  - %s" % reason)
    for fact in module_dict["facts"]:
        print("  指标 %s：data_status=%s，validation_status=%s，source_authority=%s"
              % (fact["indicator"], fact.get("data_status"), fact.get("validation_status"),
                 fact.get("source_authority")))


def build_and_write(module="A_SHARE", week_id=None):
    module_dict, meta = assemble(module, week_id=week_id)
    write_module_facts_atomic(module_dict, module=module)
    # Idempotency self-check: a second assemble must match business fields.
    again, _ = assemble(module, week_id=week_id)
    idempotent = _business_fields(module_dict) == _business_fields(again)
    verification = {"idempotency": idempotent}
    generate_implementation_report(module_dict, verification=verification)
    return module_dict, meta, idempotent


def main(argv=None):
    parser = argparse.ArgumentParser(description="Unified A-share module facts builder")
    parser.add_argument("--module", default="A_SHARE")
    parser.add_argument("--week-id", dest="week_id", default=None)
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args(argv)

    module_dict, meta = assemble(args.module, week_id=args.week_id)
    print_summary(module_dict, meta)

    conflicts = meta["conflicts"]
    if conflicts:
        print("错误：检测到 week_id 冲突，未静默选择：")
        for c in conflicts:
            print("  - %s 的 week_id=%s 与模块 week_id=%s 不一致" % (c["indicator"], c["week_id"], meta["week_id"]))

    if args.validate_only:
        print("仅校验模式：未写入模块文件。")
        conclusion = final_conclusion(module_dict)
        print("最终判定：%s" % conclusion)
        # Non-zero exit on hard failure or unresolved conflict.
        if module_dict["module_completeness"]["status"] == "FAILED" or conflicts:
            return 1
        return 0

    # Default action is to build (also when --build is passed).
    module_dict, meta, idempotent = build_and_write(args.module, week_id=args.week_id)
    print("已原子写入：%s" % config.module_fact_path(args.module))
    print("实施报告：%s" % config.implementation_report_path(args.module))
    print("幂等自检：%s" % ("PASS" if idempotent else "FAIL"))
    print("最终判定：%s" % final_conclusion(module_dict))
    if module_dict["module_completeness"]["status"] == "FAILED":
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
