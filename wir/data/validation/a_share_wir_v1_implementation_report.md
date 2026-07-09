# A股 WIR V1 闭环 实施报告

- 生成时间：2026-07-08（Asia/Shanghai）
- 范围：A股事实层 + 估值 + 模块聚合 + 历史归档 + WIR独立页面（无AI分析、无V7联动）

## 1. 开始前项目状态

- 已有模块：`csi300`、`index_collector`、`market_turnover`、`module_facts`（统一构建器）。
- 采集器均只写单指标事实；仅统一构建器写 `a_share_weekly.json`（审计确认）。
- 模块状态已拆分为 `module_completeness` / `module_confidence`；week_id 统一为 2026-W28。
- 开始前测试：`python3 -m unittest discover tests` → **111 通过，0 失败**。

## 2. 新增和修改文件

新增：
- `wir/scripts/valuation/`（config / models / time_utils / http_client / parsers / fetchers / raw_store / storage / validation / weekly / source_validation / run，共12个文件）
- `wir/scripts/module_facts/archive.py`（历史归档）
- `wir/scripts/pipeline/`（统一命令行入口）
- `wir/web/`：`index.html`、`assets/style.css`、`assets/app.js`、`data_adapter/builder.py`、`serve.py`、`data/wir_data.json|js`（生成物）
- `wir/data/validation/valuation/a_share_valuation_source_validation.md`
- `wir/data/archive/modules/A_SHARE/2026-W28-v1.json`、`2026-W28-v2.json`
- 测试：`tests/valuation/`（40）、`tests/archive/`（8）、`tests/web_data/`（17）、`tests/module_facts/test_valuation_aggregation.py`（9）

修改：
- `wir/config/module_requirements.json`（新增两个估值必需指标 + optional_indicators 支持）
- `wir/scripts/module_facts/config.py`（TYPE_FIELDS 新增 valuation；index/turnover 输出补充最新交易日等字段）
- `wir/scripts/module_facts/loaders.py`（payload 内 source_authority 优先；加载 optional 指标）
- `wir/scripts/module_facts/a_share_builder.py`（optional 指标聚合；完整度仅按 required 计算）
- `tests/module_facts/helpers.py`（估值 fixture）

## 3. 估值数据源验证结果

详见 `wir/data/validation/valuation/a_share_valuation_source_validation.md`。

- 沪深300：**PASS**（PE TTM + PB 均来自中证指数有限公司官方接口）
- 中证A500：**CONDITIONAL_PASS**（PE TTM 官方可用；PB 官方快照不覆盖 → 暂未接入）

按优先级实测：中证官方 index-perf（PE 序列）与 indexValuation 快照（PB）均可程序化访问；
交易所仅发布市场整体市盈率（口径不符）；蛋卷（整体法口径）仅作旁证，不并入正式校验。

## 4. 沪深300估值口径

- PE：**滚动市盈率（PE TTM）**，官方 `peg` 字段。口径经双重确认：官方估值快照同日
  `peg=14.45` 与 index-perf 一致，且官方前端字段映射 `pegLastYear=去年底滚动市盈率`。
- PB：官方估值快照 `pb` 字段（市净率），2026-07-07 为 1.42。
- 单位均为"倍"；日期字段 `tradeDate`（YYYYMMDD → 标准化为 YYYY-MM-DD）。

## 5. 中证A500估值口径

- PE：同上（同接口同字段，口径与沪深300一致）。
- PB：**暂未接入**。官方快照不含A500；不伪造、不用ETF估值替代、不由成分股推算。
  事实文件中 `pb=null`、`pb_status="NOT_AVAILABLE"`，页面明确显示"暂未接入"。

## 6. 估值数据日期范围

- PE TTM：2025-01-01 → 2026-07-07（官方接口单次最多返回365个交易日，已标准化入库90天窗口，
  后续每日增量累积）。
- PB（沪深300）：仅 2026-07-07 起（官方快照无历史，仅能随采集逐日积累）。

## 7. 最新估值日期

- 两个指数均为 **2026-07-07**，新鲜度 **FRESH**（估值T+1发布规则，独立于盘中价格逻辑）。

## 8. 新增事实文件

- `wir/data/facts/valuation_weekly/CSI300_VALUATION.json`：PE TTM 14.45（上周14.53，-0.55%）、PB 1.42（历史积累中）
- `wir/data/facts/valuation_weekly/CSI_A500_VALUATION.json`：PE TTM 16.67（上周16.82，-0.89%）、PB 暂未接入
- 原始响应：`wir/data/raw/valuation/csindex_perf/`、`csindex_valuation/`（含请求参数、哈希）
- 标准化：`wir/data/normalized/valuation/CSI300.csv`、`CSI_A500.csv`

## 9. A股模块完整度

**COMPLETE**（required=5：CSI300、CSI_A500、A_SHARE_TURNOVER、CSI300_VALUATION、
CSI_A500_VALUATION，available=5，missing=[]，failed=[]）。
A500 的 PB 暂未接入不影响该指标有效性（核心字段为 pe_ttm），已在事实与页面中显式标示。

## 10. A股模块置信度

**MEDIUM**。原因：
- CSI300 backup source is stale（备源滞后）
- CSI_A500 is primary-only (non-official source)
- A_SHARE_TURNOVER / CSI300_VALUATION / CSI_A500_VALUATION uses official primary-only sources

官方单源不判LOW；PRIMARY_ONLY不等同数据缺失（两者为独立维度）。

## 11. 历史归档实现

- 目录：`wir/data/archive/modules/A_SHARE/`，文件名 `{week_id}-v{n}.json`。
- 结构：`archive_metadata`（module/week_id/version/archived_at/data_cutoff/builder_version/
  完整度/置信度/partial_week）+ `module_fact` 全量快照。
- 规则实测：部分周默认拒绝归档（需 `--allow-partial-archive`）；同版本拒绝覆盖
  （需 `--new-version` 生成 v+1）；原子写入；写后 chmod 0444 不可变；实时模块文件与归档分离。
- 当前已归档：2026-W28 v1、v2（演示版本机制，均为显式允许的部分周归档）。

## 12. 页面入口

- 生成页面数据：`python3 -m wir.scripts.pipeline.run --module A_SHARE --build-web-data`
- 本地打开：直接双击 `wir/web/index.html`（数据经 `data/wir_data.js` 嵌入，支持 file://），
  或 `python3 wir/web/serve.py 8742` 后访问 `http://127.0.0.1:8742/`。
- 统一管道：`python3 -m wir.scripts.pipeline.run --module A_SHARE --all`（采集→事实→模块→页面数据；
  归档需显式 `--archive`）。

## 13. 页面包含的模块

顶部（模块/周次/周期/数据截止/构建时间/完整度/置信度/部分周标识）、指数事实区（沪深300、
中证A500 周涨跌幅+状态标签）、成交额区（本周/上周日均、周环比、20日均值、有效交易日）、
估值区（双指数 PE TTM/PB、周变化、最新估值日期）、数据质量区（完整度/置信度/原因/各指标
状态与来源折叠明细）、历史周次区（当前周/归档周切换、版本与归档时间显示）。
中文界面、卡片式、状态标签、无红绿买卖暗示、声明"仅展示事实，不构成投资建议"。

## 14. 异常状态支持情况

页面/适配层实测支持：模块文件不存在、JSON损坏（中文错误横幅）、归档为空（提示文案）、
历史文件损坏（该周次标"损坏"、点击显示错误、不白屏）、估值未接入（"暂未接入"）、
数据缺失（占位标签，绝不显示0）、STALE（"数据过期"）、校验失败（"校验失败"）、
week_id冲突（"周次冲突"徽标）、PARTIAL/FAILED/UNKNOWN（状态徽标）、无数据引导错误卡片、
JS渲染异常兜底横幅。浏览器实测：无控制台错误、无任何远程网络请求、历史切换正常。

## 15. 所有测试执行结果

命令：`python3 -m unittest discover tests`
**185 个测试全部通过（0 失败 0 错误）**：valuation 40、market_turnover 50、module_facts 37
（含估值聚合9）、csi300 25、web_data 17、archive 8、index_collector 8。
执行顺序独立性实测（5指标）：流程A（指数→成交额）=流程B（成交额→指数）=流程C（仅构建器×2），
除 generated_at 外业务字段完全一致。

## 16. 已知风险

- 东方财富K线接口本次运行期间出现瞬时断连（RemoteDisconnected）；指数事实来自当日早间
  成功采集（收盘前重采结果等价——未收盘当日数据本就丢弃）。管道已加3次重试并显式报错。
- 估值PE为官方单源（PRIMARY_ONLY），无同口径独立第二源可交叉校验。
- 沪深300 PB 无官方历史，周变化需1周采集积累后才可计算（当前为 null + NO_HISTORY）。
- 中证A500 PB 暂未接入，待官方或可靠同口径来源出现。
- 官方接口均无公开SLA；快照按 indexName 中文匹配（无indexCode），字段变更需维护。
- 无内置交易日历，节假日新鲜度可能为 UNKNOWN（保守，不误判FRESH）。

## 17. 未完成内容

- 中证A500 PB（无可靠来源，暂未接入，页面明示）。
- 沪深300 PB 周变化（历史积累中）。
- 美股/黄金/宏观模块、AI分析、关键事件——均为本任务禁止范围，未实施。

## 18. 最终判定

**CONDITIONAL_READY**

理由：闭环全部打通（采集→校验→事实→聚合→归档→页面），完整度 COMPLETE、185测试全过、
页面浏览器实测通过；但 A500 PB 暂未接入、PB 周变化待历史积累、估值为官方单源、
且东财接口本次出现瞬时不稳定。以上均已显式标示，不影响事实层正确性。
待 PB 历史积累一周且东财接口稳定后可复核升级为 READY_FOR_A_SHARE_WIR_V1。
