# 美股 WIR 数据源验证报告

- 验证时间：2026-07-09（Asia/Shanghai）/ 2026-07-08 晚（America/New_York）
- 验证方式：全部实际请求并核对返回内容与口径，禁止只看文档

## 总览

| 指标 | 最终源 | 权威等级 | 最新日期 | 结论 |
|---|---|---|---|---|
| NASDAQ100 | Yahoo chart `^NDX`（主）+ FRED `NASDAQ100`（官方渠道交叉校验） | NON_OFFICIAL_MARKET_SOURCE（备源官方渠道） | 2026-07-08 | **PASS** |
| SP500 | Yahoo chart `^GSPC`（主）+ FRED `SP500`（官方渠道交叉校验） | NON_OFFICIAL_MARKET_SOURCE（备源官方渠道） | 2026-07-08 | **PASS** |
| US10Y_NOMINAL_YIELD | FRED `DGS10`（财政部/H.15） | OFFICIAL_GOVERNMENT | 2026-07-07 | **PASS** |
| US10Y_REAL_YIELD | FRED `DFII10`（TIPS） | OFFICIAL_GOVERNMENT | 2026-07-07 | **PASS** |
| US5Y_REAL_YIELD | FRED `DFII5`（TIPS） | OFFICIAL_GOVERNMENT | 2026-07-07 | **PASS** |
| DOLLAR_INDEX | FRED `DTWEXBGS`（美联储H.10广义名义美元指数） | OFFICIAL_GOVERNMENT | 2026-07-02 | **CONDITIONAL_PASS**（发布滞后约1周） |
| VIX | Cboe 官方历史CSV | OFFICIAL_EXCHANGE | 2026-07-08 | **PASS** |
| NASDAQ100_VALUATION | 无可靠可程序化来源 | — | — | **FAIL（暂未接入）** |
| SP500_VALUATION | 无可靠可程序化来源 | — | — | **FAIL（暂未接入）** |

## 1. 指数价格：NASDAQ100 / SP500

- 请求地址：`https://query1.finance.yahoo.com/v8/finance/chart/{symbol}`，参数 `range=6mo&interval=1d`
- 返回字段：`chart.result[0].timestamp[]` + `indicators.quote[0].{open,high,low,close,volume}`；时区元数据 `exchangeTimezoneName=America/New_York`
- 日期处理：Unix 时间戳→纽约时区日期；未收盘的当日K线被丢弃（收盘判定 16:00 ET，夏令时由时区库处理，见第6节）
- 历史范围：range 参数可到 max；采集窗口 6 个月
- 增量：支持（按日期幂等合并）
- **口径核验**：Yahoo `^NDX` 收盘 与 FRED `NASDAQ100`（Nasdaq OMX 官方渠道数据）逐日完全一致（07-07: 29173.02 = 29173.020）；`^GSPC` 与 FRED `SP500`（S&P DJI 官方渠道）一致（07-08: 7482.71 = 7482.71）。82/83 个共同交易日全部在 0.5% 容差内（实际逐日相等）
- 校验设计：主源 Yahoo（非官方，新鲜）+ 备源 FRED（官方渠道，滞后 0-1 交易日）→ PASS / PASS_WITH_STALE_BACKUP
- 已知限制：Yahoo 为非官方接口，无 SLA；FRED 的 SP500 序列仅保留最近10年（本用途足够）
- 落选源：**Stooq**（返回 JavaScript 反爬验证页，无法程序化访问，FAIL）；**Nasdaq 官方 api.nasdaq.com**（可访问但仅当日快照，无历史序列）

## 2. 利率：DGS10 / DFII10 / DFII5

- 请求地址：`https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}&cosd={start}`
- 序列描述（FRED 官方）：
  - `DGS10`：Market Yield on U.S. Treasury Securities at 10-Year Constant Maturity（H.15）
  - `DFII10` / `DFII5`：10年/5年期 TIPS（inflation-indexed）恒定期限收益率，即实际利率
- 单位：百分比（percent）；频率：日频（工作日）；缺失规则：节假日行值为**空字符串**（fredgraph.csv 格式；FRED 其他格式用 `.`）——解析器同时跳过 `""` 与 `"."`，绝不写 0
- 实测：2026-07-03（独立日补休）为空值；最新观察 2026-07-07，符合 H.15 T+1 发布节奏
- 负值：TIPS 实际利率可为负（2020-2021 曾为 -1%+），校验不使用 value>0
- 增量：支持（cosd 起始日参数）
- **接入注意（已实测）**：FRED 边缘节点对未知/浏览器 UA 的 urllib 请求挂起不响应，对 curl 风格 UA 正常返回；采集器对 FRED 使用 curl 兼容 UA（`curl/8.4.0`），报告如实记录

## 3. 美元指数：DTWEXBGS

- **真实口径：美联储 H.10 广义名义美元指数（Nominal Broad U.S. Dollar Index），不是 ICE 美元指数 DXY**
- 与 DXY 区别：DXY 为 ICE 私有指数，6种货币固定权重（欧元约57.6%）；美联储广义指数覆盖26个贸易伙伴货币、贸易加权、2006年1月=100，两者水平与波动不可比
- ICE 官方 DXY 序列无免费程序化通道（ICE 数据授权收费）；Stooq `DX.F` 被反爬拦截；Yahoo `DX-Y.NYB` 可访问但为非官方源且无法交叉核验 → 按规范选择官方广义指数并真实命名
- 单位：指数点；频率：日频；发布节奏：H.10 每周一发布至上周五（实测滞后：验证当日最新为 2026-07-02，滞后4个交易日）
- 新鲜度规则：按其发布节奏单独设计——观察日距今 ≤12 自然日为 FRESH，≤19 为 UNKNOWN，更久为 STALE
- 结论：CONDITIONAL_PASS（口径可靠但滞后约一周；页面须展示真实口径名与观察日期）

## 4. VIX

- 请求地址：`https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv`
- 返回字段：`DATE,OPEN,HIGH,LOW,CLOSE`；日期格式 MM/DD/YYYY（解析为 ISO）
- 历史范围：1990-01-02 至今（9224 行）；最新 2026-07-08；官方交易所来源（Cboe）
- 增量：全量下载后按日期幂等合并；未收盘当日行被丢弃
- 结论：PASS

## 5. 估值（NASDAQ100_VALUATION / SP500_VALUATION）

逐一验证的候选源与拒绝理由：

| 候选 | 结果 | 拒绝理由 |
|---|---|---|
| Nasdaq 官方 `api.nasdaq.com/api/quote/NDX/summary?assetclass=index` | 可访问 | 返回仅价格摘要，**无估值字段** |
| S&P DJI / Nasdaq Global Indexes 官方估值数据 | 不可用 | 需授权 API/付费订阅，无公开程序化通道 |
| WSJ P/E & Yields 页面 | 可访问 | HTML 页面，仅当期快照、无历史；标普为 Birinyi 口径、纳指相关为估算，**TTM/Forward 口径混杂不可逐日追溯** |
| multpl.com | 可访问 | 第三方估算、仅标普月频、无纳指100，口径非官方 |
| QQQ / SPY ETF 估值 | 明确禁止 | ETF 基金口径 ≠ 指数口径，规范禁止冒充 |

**结论：两个估值指标 FAIL，V1 设为 optional「暂未接入」，页面不显示 0，不用 ETF 估值替代，不混用 Forward/TTM。**

## 6. 时区处理验证

- `America/New_York` 时区经真实DST校验：7月为EDT（UTC-4）、1月为EST（UTC-5），均自动应用，不写死偏移
- 跨解释器兼容：本机存在两个 python3——`/usr/bin/python3`（3.9.6，含 stdlib `zoneinfo`）与
  `/usr/local/bin/python3`（3.7.1，含 `dateutil` 但无 `zoneinfo`）。`time_utils` 优先用 `zoneinfo`，
  在 3.7 下回退到 `dateutil.tz.gettz`，两个解释器下时区与DST均正确；ISO 周计算避开 3.8+ 的
  `date.fromisocalendar`，全模块保持与 WIR 其余代码一致的 3.7 兼容（366 个测试在两个解释器下均通过）
- 未收盘交易日判定：NY 当地 16:00 后当日 bar 才被接受；北京时间日期不参与美股交易日判定
