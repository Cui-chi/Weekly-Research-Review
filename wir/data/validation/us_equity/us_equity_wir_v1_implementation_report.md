# 美股 WIR V1 闭环 实施报告

- 生成时间：2026-07-09（Asia/Shanghai）
- 范围：美股事实采集 + 模块Facts + 历史归档 + 页面模块切换 + 定时任务 + 执行记录（无AI分析、无V7联动）

## 1. 开始前项目状态

- A股闭环已完成：CSI300/CSI_A500/成交额/双估值采集器、统一模块构建器、归档、页面、jobs任务系统（A股daily/weekly）、launchd配置、执行记录与页面运行状态。
- 采集器只写单指标Facts；仅统一构建器写模块文件；归档框架已模块参数化。

## 2. 开始前测试结果

`python3 -m unittest discover tests` → **206 通过，0 失败**。

## 3. 新增和修改文件

新增：
- `wir/scripts/us_equity/`（config / models / time_utils / http_client / raw_store / parsers / fetchers / storage / validation / weekly / run，共12个文件）
- `wir/scripts/jobs/run_daily_us.py`、`run_weekly_us.py`
- `wir/scheduler/launchd/com.wir.us-equity.daily-refresh.plist`、`com.wir.us-equity.weekly-archive.plist`
- `wir/data/validation/us_equity/us_equity_source_validation.md`、本报告
- 数据目录：`wir/data/raw/us_equity/{yahoo,fred,fred_backup,cboe}/`、`normalized/us_equity/`（7个CSV）、`facts/us_equity_weekly/`（7个JSON）、`archive/modules/US_EQUITY/`
- 测试：`tests/us_equity/`（parsers 18 / validation 23 / weekly 12）、`tests/module_facts/test_us_equity_aggregation.py`（9）、`tests/archive/test_module_isolation.py`（4）、`tests/web_data/test_multi_module.py`（6）、`tests/jobs/test_us_jobs.py`（10）

修改（均为增量扩展，不改A股口径）：
- `wir/config/module_requirements.json`（新增 US_EQUITY：7 required + 2 optional 估值）
- `wir/scripts/module_facts/config.py`（TYPE_FIELDS 新增 `yield`、`market_indicator`）
- `wir/scripts/module_facts/a_share_builder.py`（`week_lag_tolerant` 豁免：已知发布滞后的官方序列不参与周次冲突判定，也不投票目标周；A股行为不变）
- `wir/scripts/jobs/config.py`（4个任务名、按模块的 steps/锁/latest 映射；A股沿用原路径）
- `wir/scripts/jobs/{lock,models,execution_store,data_result,catch_up,run}.py`（模块参数化，默认值保持A股行为）
- `wir/scripts/pipeline/run.py`（`--module US_EQUITY` 支持）
- `wir/web/data_adapter/builder.py`（多模块 payload、yields/market_indicators 映射、任务记录按 job 前缀过滤）
- `wir/web/assets/app.js`（A股/美股本地切换、利率/美元与波动率区块、按模块的自动化与历史）
- `wir/scheduler/launchd/{install,uninstall,status}.sh`（覆盖4个任务）
- `tests/scheduler/test_launchd.py`（美股 plist 断言）

## 4. 数据源验证结果

详见 `us_equity_source_validation.md`。逐指标结论：NASDAQ100 PASS、SP500 PASS、三个利率 PASS、DOLLAR_INDEX CONDITIONAL_PASS（官方但发布滞后约1周）、VIX PASS、两个估值 FAIL（暂未接入）。
落选源记录：Stooq（JS反爬）、ICE官方DXY（需授权）、Nasdaq官方API（无历史/无估值）、WSJ（快照口径混杂）、multpl（第三方估算）。
实测注意：FRED 边缘节点仅放行 curl 风格 UA，采集器对 FRED 使用 `curl/8.4.0` UA（报告如实记录）。

## 5. 纳斯达克100

- 主源 Yahoo chart `^NDX`（OHLCV，纽约时区，未收盘bar丢弃）+ 备源 FRED `NASDAQ100`（Nasdaq官方渠道）交叉校验：82个共同交易日**逐日相等** → validation **PASS**
- 最新交易日 2026-07-08，FRESH；本周涨跌 **-0.26%**（29252.56 vs 上周 29328.87）

## 6. 标普500

- 主源 Yahoo `^GSPC` + 备源 FRED `SP500`（S&P DJI官方渠道）：83个共同日相等 → **PASS**
- 最新交易日 2026-07-08，FRESH；本周涨跌 **-0.01%**

## 7-9. 利率（FRED官方，H.15/TIPS）

| 指标 | 最新值 | 观察日 | 周变化 | 状态 |
|---|---|---|---|---|
| US10Y_NOMINAL_YIELD（DGS10） | 4.55% | 2026-07-07 | **+6.0bp**（+0.06pp） | FRESH / PRIMARY_ONLY |
| US10Y_REAL_YIELD（DFII10） | 2.30% | 2026-07-07 | **+4.0bp** | FRESH / PRIMARY_ONLY |
| US5Y_REAL_YIELD（DFII5） | 1.99% | 2026-07-07 | **0.0bp** | FRESH / PRIMARY_ONLY |

- 周变化主口径为百分点/基点；相对涨跌幅不作为主展示
- "."与空字符串缺失标记跳过不写0（实测 2026-07-03 假日空值）；负实际利率合法（校验不含 value>0）
- 新鲜度按 T+1 发布节奏独立设计（滞后1个工作日内 FRESH）

## 10. 美元指数口径

- **美联储 H.10 广义名义美元指数（FRED DTWEXBGS），真实命名，非DXY**；页面口径行明示"非ICE美元指数DXY"
- 最新 120.69（观察日 2026-07-02），周变化 -0.20（-0.16%）；按其发布节奏（滞后≤12自然日）判 FRESH
- 因结构性发布滞后，模块聚合对其启用 `week_lag_tolerant` 豁免（连同三个T+1利率序列），fact 仍保留真实观察周与观察日期，不伪造对齐

## 11. VIX

- Cboe 官方历史CSV（OFFICIAL_EXCHANGE），1990年至今全量OHLC
- 最新 16.90（2026-07-08），周变化 +1.09（+6.89%）；FRESH / PRIMARY_ONLY；Facts层无任何"恐慌"类解释字段

## 12. 估值验证结果

无可靠可程序化的指数级 PE TTM 来源（官方需授权、公开源口径不可确认）→ **暂未接入**，设为 optional，页面显示"估值暂未接入"，不显示0，不用QQQ/SPY估值冒充，不混用Forward/TTM。

## 13. 单指标Facts

`wir/data/facts/us_equity_weekly/`：NASDAQ100 / SP500（index_return，与A股同构）、US10Y_NOMINAL_YIELD / US10Y_REAL_YIELD / US5Y_REAL_YIELD（yield，含pp与bp双字段）、DOLLAR_INDEX / VIX（market_indicator，含caliber）。缺上周数据时变化字段为 null 并带 `weekly_change_unavailable_reason`。

## 14. 美股模块完整度

**COMPLETE**（required=7，available=7，missing=[]，failed=[]）。optional 估值缺失不降级。

## 15. 美股模块置信度

**MEDIUM**。原因：五个官方单源指标（利率×3、美元、VIX）为 official primary-only；两个指数为双源 PASS。官方单源不判 LOW。

## 16. 美股历史归档

- `wir/data/archive/modules/US_EQUITY/2026-W28-v1.json`（chmod 444 只读）
- 实测：部分周默认拒绝（需 `--allow-partial-archive`）、同版本拒绝覆盖、new-version 递增、原子写入、与A股目录物理隔离（A股 v1/v2 不受影响）

## 17. 页面入口与模块切换

- 生成数据：`python3 -m wir.scripts.pipeline.run --module US_EQUITY --build-web-data`（单文件内嵌 A股+美股 双模块数据）
- 打开：双击 `wir/web/index.html` 或 `python3 wir/web/serve.py`
- 顶部"A股/美股"切换为纯本地状态切换；美股区块：指数 / 利率(bp) / 美元与波动率 / 估值(暂未接入) / 数据质量 / 自动化(按模块过滤) / 独立历史周次

## 18. daily 实际执行结果

`python3 -m wir.scripts.jobs.run --job US_EQUITY_DAILY_REFRESH --trigger MANUAL`
→ **SUCCESS**（exit 0），11步全过（VALUATION_FETCH 显式SKIPPED、ARCHIVE 显式SKIPPED），latest_us_trade_date=2026-07-08。
CATCH_UP 无缺口实测正确 SKIPPED。

## 19. weekly dry-run 结果

`python3 -m wir.scripts.jobs.run --job US_EQUITY_WEEKLY_ARCHIVE --trigger MANUAL --dry-run`
→ **SUCCESS**，ARCHIVE 步骤 SKIPPED 并输出归档预检（当前 partial_week=true 会阻止正式归档），未产生归档文件。

## 20. launchd 配置

- `wir/scheduler/launchd/com.wir.us-equity.daily-refresh.plist`：每天 09:30（Asia/Shanghai，覆盖前一纽约交易日收盘）
- `com.wir.us-equity.weekly-archive.plist`：每周六 12:00
- install/uninstall/status 已覆盖4个任务；RunAtLoad=false；**未自动安装**（需手动 `sh wir/scheduler/launchd/install.sh`）
- 锁隔离：`a_share_wir.lock` / `us_equity_wir.lock`，两模块可并行、同模块互斥、陈旧锁自动清理（实测+测试覆盖）

## 21. 全部测试结果

`python3 -m unittest discover tests` → **298 通过，0失败**（原206 + 新增92）。

## 22. A股回归结果

- 原206个测试无一修改、全部通过
- A股模块复核：COMPLETE / MEDIUM / week 2026-W28（5/5指标）
- A股页面区块、归档（v1/v2）、latest.json、summary 文件路径与行为不变；浏览器实测A股页正常且与美股互切无残留

## 23. 已知风险

- Yahoo 为非官方接口无SLA；已由 FRED 官方渠道逐日交叉校验兜底，Yahoo失效时 validation 会显式降级（UNAVAILABLE），不静默
- 美元指数发布滞后约1周：周度事实描述的是最近可得观察周，页面已展示真实观察日期与口径
- 无内置美国假日日历：假日次日新鲜度保守判 UNKNOWN（不误判FRESH）
- FRED 对 UA 的放行策略可能变化；http_client 已参数化 UA 便于调整
- 美股估值暂未接入（无可靠来源）
- FRED SP500/NASDAQ100 序列有10年保留窗口（仅用于近窗口交叉校验，无影响）

## 24. 未完成内容

- NASDAQ100/SP500 估值（无可靠指数级口径来源，optional + 页面"暂未接入"）
- 黄金/宏观模块、AI分析、通知、数据库——本任务禁止范围，未实施

## 25. 最终判定

**CONDITIONAL_READY**

理由：美股七个必需指标全链路打通并实测（采集→校验→Facts→聚合COMPLETE→归档→页面切换→daily成功→weekly dry-run→launchd配置），298测试全过、A股零回归；但估值暂未接入、美元指数为滞后口径（已如实标示）、指数主源为非官方（有官方渠道交叉校验）。以上不影响已接入事实的正确性。待估值可靠来源出现或运行数周稳定后可复核升级为 READY_FOR_US_EQUITY_WIR_V1。
