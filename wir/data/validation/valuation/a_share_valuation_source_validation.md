# A股估值 数据源验证报告

- 生成时间：2026-07-08T15:25:27.185667+08:00
- 估值范围：沪深300 PE/PB、中证A500 PE/PB

## 一、候选数据源与优先级

按 官方指数公司 → 交易所 → 可靠结构化接口 → 第三方 顺序实测：

1. **中证指数有限公司 index-perf**（`https://www.csindex.com.cn/csindex-home/perf/index-perf`）：日度序列，含 `peg` 字段。
   经与官方估值快照对照（同日 `peg` 完全一致，且前端字段映射 `PETTM=滚动市盈率`、
   `pegLastYear=去年底滚动市盈率`），确认 **`peg` = 滚动市盈率（PE TTM）**，`pe` 为静态市盈率。
2. **中证指数有限公司 indexValuation 快照**（`https://www.csindex.com.cn/csindex-home/data-service/indexValuation`）：
   官方估值快照，含 `pe`(静态)/`peg`(滚动)/`pb`(市净率)/`dp`(股息率)，
   仅覆盖 8 个主要指数（含沪深300，**不含中证A500**），且**仅最新交易日**、不支持历史查询。
3. 交易所（上交所/深交所）：仅发布市场整体市盈率，不提供指数级 PE/PB，不满足口径。
4. 蛋卷基金 index_eva（第三方参考）：沪深300 PE/PB 历史（整体法口径，与官方口径不同），
   无中证A500。仅作旁证参考，不作为正式源，不与官方口径混算。

## 二、逐指数验证

### 沪深300（CSI300，指数代码 000300）

- PE TTM：可用。请求：`https://www.csindex.com.cn/csindex-home/perf/index-perf?indexCode=000300&startDate=20250114&endDate=20260708`
  - 历史行数：356（2025-01-14 → 2026-07-07），最新 PE TTM = 14.45
  - 口径：滚动市盈率（PE TTM），官方 `peg` 字段；日期字段 `tradeDate`（YYYYMMDD）；单位：倍。
- PB：可用（官方快照）。最新日 2026-07-07，PB = 1.42。
  - 限制：快照仅最新交易日，无历史查询；PB 历史仅能由本系统逐日采集积累，
    因此初期 `previous_week_pb` 与周变化为 null（明确标示，不推算）。
- 是否指数估值而非ETF估值：是（中证指数公司官方指数口径）。
- 频率限制/稳定性：未见显式限频；官方接口无公开SLA，已保存原始响应可追溯。
- **结论：PASS**

### 中证A500（CSI_A500，指数代码 000510）

- PE TTM：可用。请求：`https://www.csindex.com.cn/csindex-home/perf/index-perf?indexCode=000510&startDate=20250114&endDate=20260708`
  - 历史行数：356（2025-01-14 → 2026-07-07），最新 PE TTM = 16.67
  - 口径：滚动市盈率（PE TTM），官方 `peg` 字段；日期字段 `tradeDate`（YYYYMMDD）；单位：倍。
- PB：不可用（index not covered by official valuation snapshot）。
  - 官方快照覆盖指数：上证指数、上证180、上证50、沪深300、上证380、红利指数、中证红利、中证500
  - 处理：**暂未接入**。不伪造、不用ETF估值替代、不由成分股推算。
- 是否指数估值而非ETF估值：是（中证指数公司官方指数口径）。
- 频率限制/稳定性：未见显式限频；官方接口无公开SLA，已保存原始响应可追溯。
- **结论：CONDITIONAL_PASS**

## 三、口径一致性

- 两个指数的 PE 均取自同一官方接口同一字段（`peg`，滚动市盈率），口径一致。
- 沪深300 PB 来自官方估值快照 `pb` 字段；A500 无 PB，不存在混口径。
- 蛋卷（整体法）与官方同日对照：沪深300 PE 14.31 vs 官方 14.45、PB 1.4457 vs 官方 1.42，
  差异约 1%~2%，属计算方法差异，故仅作旁证，不并入正式校验。

## 四、最终结论

- CSI300：**PASS**
- CSI_A500：**CONDITIONAL_PASS**

