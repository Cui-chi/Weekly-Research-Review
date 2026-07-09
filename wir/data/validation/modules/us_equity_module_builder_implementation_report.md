# A股模块事实统一构建器 实施报告

- 生成时间：2026-07-09T09:30:47.613587+08:00
- builder_version：1.0

## 1. 新增和修改文件

新增统一构建器 `wir/scripts/module_facts/`：
- `wir/scripts/module_facts/__init__.py`
- `wir/scripts/module_facts/config.py`
- `wir/scripts/module_facts/models.py`
- `wir/scripts/module_facts/loaders.py`
- `wir/scripts/module_facts/completeness.py`
- `wir/scripts/module_facts/confidence.py`
- `wir/scripts/module_facts/a_share_builder.py`
- `wir/scripts/module_facts/storage.py`
- `wir/scripts/module_facts/time_utils.py`
- `wir/scripts/module_facts/report.py`
- `wir/scripts/module_facts/run.py`
- `wir/config/module_requirements.json`（必需指标与来源权威等级配置）
- `tests/module_facts/`（聚合/完整度/置信度/幂等/顺序/原子写入测试）

修改（停止自行聚合与写模块文件，改为薄封装委托统一构建器）：
- `wir/scripts/index_collector/module_facts.py`
- `wir/scripts/index_collector/run.py`
- `wir/scripts/market_turnover/module_facts.py`
- `wir/scripts/market_turnover/run.py`

## 2. 哪些采集器停止写模块文件

- 指数采集器（index_collector）：只写 `facts/index_weekly/<INDICATOR>.json`，不再写 `a_share_weekly.json`。
- 成交额采集器（market_turnover）：只写 `facts/market/a_share_turnover_weekly.json`，不再写 `a_share_weekly.json`。
- 仅 `wir/scripts/module_facts/`（统一构建器）可写 `a_share_weekly.json`。

## 3. 统一构建器入口

```bash
python -m wir.scripts.module_facts.run --module A_SHARE --build
python -m wir.scripts.module_facts.run --module A_SHARE --validate-only
python -m wir.scripts.module_facts.run --module A_SHARE --week-id 2026-W28 --build
```

## 4. 当前三个必需指标状态

- NASDAQ100（纳斯达克100）：weekly_return=-0.0026133821896312526；data_status=FRESH；validation_status=PASS；source_authority=NON_OFFICIAL_MARKET_SOURCE
- SP500（标普500）：weekly_return=-7.086147456070169e-05；data_status=FRESH；validation_status=PASS；source_authority=NON_OFFICIAL_MARKET_SOURCE
- US10Y_NOMINAL_YIELD（美国10年期国债名义收益率）：；data_status=FRESH；validation_status=PRIMARY_ONLY；source_authority=OFFICIAL_GOVERNMENT
- US10Y_REAL_YIELD（美国10年期TIPS实际利率）：；data_status=FRESH；validation_status=PRIMARY_ONLY；source_authority=OFFICIAL_GOVERNMENT
- US5Y_REAL_YIELD（美国5年期TIPS实际利率）：；data_status=FRESH；validation_status=PRIMARY_ONLY；source_authority=OFFICIAL_GOVERNMENT
- DOLLAR_INDEX（美联储广义美元指数）：weekly_return=-0.0016246631140258705；data_status=FRESH；validation_status=PRIMARY_ONLY；source_authority=OFFICIAL_GOVERNMENT
- VIX（VIX波动率指数）：weekly_return=0.06894370651486392；data_status=FRESH；validation_status=PRIMARY_ONLY；source_authority=OFFICIAL_EXCHANGE

## 5. 当前完整度结果

- module_completeness.status：**COMPLETE**
- required_count=7，available_count=7
- missing_indicators=[]
- failed_indicators=[]

## 6. 当前置信度结果

- module_confidence.level：**MEDIUM**

## 7. 置信度判定原因

- US10Y_NOMINAL_YIELD uses official primary-only sources
- US10Y_REAL_YIELD uses official primary-only sources
- US5Y_REAL_YIELD uses official primary-only sources
- DOLLAR_INDEX uses official primary-only sources
- VIX uses official primary-only sources

说明：`source_authority`（来源权威等级）与 `validation_status`（验证状态）为两个独立维度。官方单源（OFFICIAL_EXCHANGE + PRIMARY_ONLY）属高权威但缺独立交叉验证，计为 MEDIUM，不因 PRIMARY_ONLY 就判为低质量。

## 8. 执行顺序独立性测试

- 由 `tests/module_facts/test_order_idempotency.py` 覆盖：构建器为单指标事实文件的纯函数，与采集器运行先后顺序无关。

## 9. 幂等测试

- 重复构建（忽略 generated_at）结果一致：**PASS**

## 10. 原子写入测试

- 由 `tests/module_facts/test_storage.py` 覆盖：先写临时文件并校验JSON，再 os.replace 原子替换；失败保留旧文件。

## 11. 全部测试结果

- 命令：`python3 -m unittest discover tests`（见运行输出）

## 12. 已知风险

- 兼容字段 `module_status` 仍写入（= module_completeness.status），供旧代码读取；后续确认无消费方后可移除（见迁移说明）。
- 采集器 `--all`/`--generate-module-facts`/`--update-module-facts` 现委托统一构建器；若外部脚本直接调用旧 `build_module_facts`/`upsert_module_fact`，行为已改为委托，返回结构不同。
- 置信度规则基于当前来源画像；未来引入官方双源/第三方核验源时需扩展 confidence 规则与配置。
- week_id 冲突时构建器标记冲突指标为 failed 并降级完整度，不静默选择；需依赖采集器按同一周产出。

## 迁移说明（module_status → module_completeness/module_confidence）

- 旧字段 `module_status` 语义被拆分：完整度 → `module_completeness.status`，置信度 → `module_confidence.level`。
- 当前保留 `module_status = module_completeness.status` 作为过渡兼容；不得再用它表达置信度。
- 可移除的兼容代码：`index_collector/module_facts.py`、`market_turnover/module_facts.py` 两个薄封装，以及 `module_status` 兼容字段，待所有消费方切换到新字段后删除。

## 13. 最终结论

**READY_FOR_NEXT_A_SHARE_INDICATOR**

