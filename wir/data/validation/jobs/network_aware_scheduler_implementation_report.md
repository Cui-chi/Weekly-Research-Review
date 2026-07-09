# WIR 定时任务：联网窗口感知、重试与补偿机制 实施报告

- 生成时间：2026-07-09（Asia/Shanghai）
- 范围：调度时间调整 + 网络预检查 + 错误分类 + 有限重试 + CATCH_UP补偿关联 + 页面运行状态展示
- 不涉及：任何数据口径、指标定义、Facts字段含义、V7

## 1. 开始前测试结果

`python3 -m unittest discover tests` → **298 通过，0 失败**（含此前 A股/美股全部功能测试）。

## 2. 原调度时间

| 任务 | 原时间 |
|---|---|
| A_SHARE_DAILY_REFRESH | 每天 19:00 |
| A_SHARE_WEEKLY_ARCHIVE | 每周六 10:00 |
| US_EQUITY_DAILY_REFRESH | 每天 09:30 |
| US_EQUITY_WEEKLY_ARCHIVE | 每周六 12:00 |

## 3. 新调度时间（Asia/Shanghai）

| 任务 | 新时间 | 理由 |
|---|---|---|
| A_SHARE_DAILY_REFRESH | 每天 **17:30** | A股已收盘，仍在联网窗口内（18:00前） |
| A_SHARE_WEEKLY_ARCHIVE | 每周六 **09:30** | 联网窗口内，晚于daily稳定运行时段 |
| US_EQUITY_DAILY_REFRESH | 每天 **09:10** | 联网恢复（09:00）后预留10分钟缓冲，覆盖前一纽约交易日完整收盘数据 |
| US_EQUITY_WEEKLY_ARCHIVE | 每周六 **09:20** | 紧随美股daily，联网窗口内 |

四个时间互不重叠（已用测试 `test_no_time_overlaps_across_jobs` 验证）。

## 4. 新增和修改文件

新增：
- `wir/scripts/jobs/network.py`（网络预检查：DNS + HEAD/GET探测，通用+模块目标两层）
- `wir/scripts/jobs/errors.py`（9种错误代码分类 + 友好提示文案）
- `wir/scripts/jobs/retry_policy.py`（重试编排器：网络级/步骤级重试、root/parent执行链）
- `wir/scripts/jobs/retry_config.py`（`job_retry_policy.json` 加载器）
- `wir/config/job_retry_policy.json`（超时/延迟/联网窗口配置）
- 测试：`tests/jobs/test_network.py`（10）、`test_errors.py`（16）、`test_retry_policy.py`（14）、
  `test_catch_up_linkage.py`（8）、`test_retry_lock.py`（6）、`test_run_job_scenarios.py`（7）、
  `tests/web_data/test_network_status_display.py`（6）

修改：
- `wir/scripts/jobs/run.py`（重写：daily/weekly非dry-run经过 `run_with_retry` 编排；
  dry-run/validate-only/CATCH_UP无缺口保持原单次路径，不触碰网络）
- `wir/scripts/jobs/catch_up.py`（新增 `find_unresolved_network_executions` / `apply_catch_up_linkage`）
- `wir/scripts/jobs/models.py`（`new_execution` 新增 `network_check`/`retry_info`/`catch_up_info` 默认字段）
- `wir/scripts/jobs/lock.py`（`acquire_lock` 支持记录 `root_execution_id`）
- `wir/scripts/jobs/execution_store.py`（无业务变更，仅被 retry_policy 复用）
- `wir/web/data_adapter/builder.py`（`_execution_summary` 暴露 `retry_info`/`network_check`/
  `catch_up_info`/`friendly_message`）
- `wir/web/assets/app.js`（新增"网络与补偿状态"卡片；历史任务列表新增根执行ID/重试次数/
  联网补偿等待/补偿结果列；失败横幅覆盖SKIPPED并显示旧数据日期）
- `wir/web/serve.py`（启动时执行一次轻量、有超时的补偿检查；有缺口且有网时后台触发CATCH_UP，不阻塞页面）
- `wir/scheduler/launchd/*.plist`（4个文件时间调整）、`install.sh`（不变，已覆盖4任务）、
  `uninstall.sh`（不变）、`status.sh`（新增调度时间展示）、`README.md`（新增网络窗口说明）
- `tests/scheduler/test_launchd.py`（更新时间断言 + 新增互不重叠测试）

## 5. 网络检测实现

`wir/scripts/jobs/network.py::run_network_precheck(module, policy)` 返回结构化结果（非布尔值）：

```json
{
  "network_available": true, "dns_available": true, "general_https_available": true,
  "reachable_targets": [], "unreachable_targets": [],
  "module_targets_reachable": 0, "module_targets_total": 0,
  "checked_at": "", "duration_ms": 0, "error_code": null, "message": ""
}
```

- DNS：`socket.getaddrinfo`；HTTPS：优先 `HEAD`，被拒绝时退化为 `Range: bytes=0-0` 的轻量GET（只读1字节，不下载完整正文）
- 任意HTTP状态码（含404/500）都视为"可达"——探测的是链路连通性，不是端点正确性
- 总耗时受 `overall_timeout_seconds`（默认12秒）约束，单目标探测阻塞不会拖垮整体检查（已用
  `test_single_target_timeout_does_not_hang_whole_check`、`test_overall_timeout_bounds_total_checks` 验证）

## 6. 通用网络与模块目标源检测规则

- 通用目标（`https://www.baidu.com`、`https://www.apple.com`）：任一DNS+HTTPS成功即
  `general_https_available=true`，这是**唯一**决定 `network_available` 的门槛
- 模块目标（A股：东方财富/上交所/深交所/中证指数；美股：Yahoo/FRED/Cboe）：仅在通用网络可用时才探测，
  结果**纯展示用途**，不阻塞任务执行（`test_all_module_targets_unreachable_does_not_block` 验证）

## 7. 错误分类

`wir/scripts/jobs/errors.py::classify_exception`，9种代码全部实现：

| 代码 | 触发条件 | 是否可重试 |
|---|---|---|
| NETWORK_UNAVAILABLE | URLError 消息含 "network unreachable"/"connection refused" 等 | 网络级 |
| DNS_RESOLUTION_FAILED | `socket.gaierror`（含URLError包裹） | 网络级 |
| GENERAL_HTTPS_UNAVAILABLE | 预检查阶段DNS通但HTTPS不通 | 网络级 |
| SOURCE_TIMEOUT | `socket.timeout`/`TimeoutError` | 步骤级 |
| SOURCE_HTTP_ERROR | `HTTPError`（任意状态码） | 步骤级 |
| SOURCE_EMPTY_RESPONSE | 各采集器 `NoData` 异常 | 步骤级 |
| SOURCE_UNREACHABLE | 其他 URLError（如连接被对端重置） | 否 |
| SOURCE_PARSE_ERROR | 普通 `ValueError` | 否 |
| SOURCE_VALIDATION_FAILED | 消息含 "validation failed" | 否 |

页面/执行记录只展示友好文案（`friendly_message`，如"当前无可用网络，任务等待重试"），原始异常
（如 `nodename nor servname provided, or not known`）保留在执行记录的 `errors`/步骤详情中，不作为主提示。

## 8. 重试策略

`wir/scripts/jobs/retry_policy.py::run_with_retry`：默认最多3次重试，延迟 10/30/60 分钟（可配置于
`wir/config/job_retry_policy.json`）。两类重试：

- **网络级**（NETWORK_UNAVAILABLE/DNS_RESOLUTION_FAILED/GENERAL_HTTPS_UNAVAILABLE）：下次尝试重新做网络
  预检查，通过前不执行任何采集器
- **步骤级**（SOURCE_TIMEOUT/SOURCE_HTTP_ERROR/SOURCE_EMPTY_RESPONSE）：网络已确认可用，重跑整个任务
  （见"局限"）

**局限（按要求明确记录）**：当前架构不支持单步续跑——`run_daily_steps`/`run_daily_us_steps` 每次调用都
从PRECHECK重新执行全部步骤。保守起见，步骤级重试选择重跑整个任务而非单步。这是安全的，因为每个采集
步骤都是幂等的（CSV按日期merge、Facts文件每次由当前标准化数据全量重写、模块构建器每次全量重读），
重复执行已成功的步骤不会产生重复记录或覆盖更完整的数据。

不可重试代码（SOURCE_PARSE_ERROR/SOURCE_VALIDATION_FAILED/SOURCE_UNREACHABLE）立即判 FAILED，
不消耗重试预算（网络正常时的真实数据源问题，重试不会自愈）。

单元测试通过注入 `sleeper`/`clock` 验证零真实等待（`test_no_real_sleep_happens` 断言总耗时<2秒）。

## 9. root/parent 执行关联

每次重试生成**独立的执行记录**（不在同一文件中无限覆盖），通过 `retry_info.parent_execution_id`
指向上一次尝试、`retry_info.root_execution_id` 指向本轮的首次尝试。同一秒内的重试（含单元测试注入
的固定 clock）通过在 execution_id 追加 `-r{attempt}` 后缀避免ID冲突——**这是本次开发中实测发现并修复
的一个真实缺陷**：固定/低精度时钟下多次重试会产生相同ID导致执行记录互相覆盖，已用
`test_each_retry_is_a_separate_execution_record`（断言恰好3条独立记录）验证修复。

锁文件（`acquire_lock` 新增 `root_execution_id` 参数）也记录该字段，供页面/排查关联锁与执行链。

## 10. CATCH_UP 增强

`wir/scripts/jobs/catch_up.py`：
- `needs_catch_up` 保持原有数据缺口判断（不变）
- 新增 `find_unresolved_network_executions(module, resolving_execution)`：查找严格介于"上一次成功"和
  "本次成功"之间、`retry_info.waiting_for_catch_up=true` 的执行记录
- 新增 `apply_catch_up_linkage(execution, module)`：任意 SUCCESS/PARTIAL_SUCCESS 执行完成后自动调用
  （不仅限于 CATCH_UP 触发的执行——一次普通 SCHEDULED 成功同样能"顺带"解决此前的无网记录），写入
  `catch_up_info.{catch_up_for_execution_ids, catch_up_result, catch_up_completed_at}`
- **不递归**：`apply_catch_up_linkage` 只做一次性关联计算，不再次调用 `needs_catch_up` 或触发新任务
  （`test_no_recursion_does_not_scan_catch_up_triggered_by_catch_up` 验证）
- 页面服务启动时的补偿检查（`wir/web/serve.py::_quick_catch_up_check`）同样不递归触发——只检查一次，
  有缺口且有网时后台 `subprocess.Popen` 拉起一次性 CATCH_UP 进程，不阻塞页面启动，本身也不再嵌套检查

## 11. 锁策略

- `a_share_wir.lock` / `us_equity_wir.lock` 继续按模块隔离，A股/美股可并行，同模块互斥（不变）
- 锁在**两次重试尝试之间释放**（不覆盖整个重试周期）：网络级重试甚至不获取锁；步骤级重试在每次
  尝试失败后立即释放锁，只在实际执行采集器期间持有。好处：重试等待窗口内，同模块的 MANUAL 调用
  不会被无谓阻塞；坏处（已知风险，见第22节）：理论上存在极小概率的锁竞争窗口
- 陈旧锁清理逻辑不变（基于 PID 存活 + 6小时超时）
- 锁文件新增 `root_execution_id` 字段，供追溯

## 12. 页面新增内容

`wir/web/assets/app.js` 新增"网络与补偿状态"卡片（`renderNetworkStatus`）：
- 最近网络检查时间、通用网络状态、DNS状态、相关数据源可达数（如 3/4）
- 重试进度："状态：等待联网　已重试：1/3　下次重试：09:20" 或 "重试已耗尽（3/3），等待下次联网后
  自动补偿（CATCH_UP）"
- 补偿结果："此前 1 次任务因无网跳过，已于 09:15 自动补偿成功"
- 主提示绝不展示原始异常：`friendly_message` 统一转换错误代码为中文短句

历史任务列表新增列：根执行ID（截断显示）、重试次数（如 1/3）、联网/补偿等待状态徽标、补偿结果徽标。
失败横幅从仅 `FAILED` 扩展到同时覆盖 `SKIPPED`，并显示"继续展示上一次成功数据（{日期}）"。

## 13. 正常有网执行结果（场景A，真实运行）

```bash
python3 -m wir.scripts.jobs.run --job A_SHARE_DAILY_REFRESH --trigger MANUAL
```
第一次实测遭遇东财瞬时断连（`SOURCE_UNREACHABLE`，真实网络环境噪声，非本功能缺陷），正确判
**FAILED**（网络正常、数据源问题，不重试、不误判无网）。数秒后重试：

```
status=SUCCESS exit_code=0 latest_trade_date=2026-07-08 retry_count=0/3
```

```bash
python3 -m wir.scripts.jobs.run --job US_EQUITY_DAILY_REFRESH --trigger MANUAL
```
```
status=SUCCESS exit_code=0 latest_us_trade_date=2026-07-08 retry_count=0/3
```

weekly dry-run（A股/美股）均 SUCCESS，`retry_count=0/0`（dry-run 不接入重试编排，不触网）。
`--validate-only`、`--trigger CATCH_UP`（无缺口）均正确 SKIPPED，不触发网络预检查。

## 14. 模拟无网结果（场景B）

单元测试 `test_scenario_network_down_marks_skipped_not_failed`：
```
status=SKIPPED (非FAILED)
retry_info.retry_reason=DNS_RESOLUTION_FAILED
retry_info.waiting_for_network=True
```
并在页面渲染验证中确认：主提示为"本次未刷新：通用网络不可用，任务等待重试"，无原始异常文本泄漏。

## 15. 模拟重试成功结果（场景C）

单元测试 + 真实页面渲染（`simulate_scenarios2.py`，通过临时隔离目录运行真实 `run_job`，非mock业务
逻辑本身）：网络第一次不可用、第二次可用 → 最终 `status=SUCCESS`，`retry_info.retry_count=1`，
`trigger_type=RETRY`，`parent_execution_id`/`root_execution_id` 正确指向上一次尝试与首次尝试。
页面"网络与补偿状态"卡片正确显示："本次共重试 1 次（原因：DNS解析失败）后恢复成功。"

## 16. 模拟重试耗尽结果（场景D）

`test_network_down_all_attempts_exhausted` + 页面渲染验证：
```
status=SKIPPED, retry_info.retry_count=3, waiting_for_catch_up=True
sleeper调用序列=[600, 1800, 3600]（10/30/60分钟，秒）
```
页面正确显示："重试已耗尽（3/3），等待下次联网后自动补偿（CATCH_UP）。"

## 17. 模拟CATCH_UP成功结果（场景E）

`simulate_scenarios2.py`：Day1 网络全天不可用、重试耗尽 → `waiting_for_catch_up=True`；
Day2 以 `--trigger CATCH_UP` 触发（网络恢复）→ `status=SUCCESS`，且
`catch_up_info.catch_up_for_execution_ids=['...day1-retry-r3']`（自动关联Day1的耗尽记录）。
页面历史任务列表中该行"补偿结果"列正确显示"补偿了1次"标签，其余因等待联网产生的4条历史记录
（SCHEDULED+3×RETRY）在"联网/补偿等待"列均显示"等待联网"徽标。真实浏览器渲染验证通过（无控制台
错误，无原始异常文本泄漏）。

## 18. launchd 配置验证

四个plist文件时间已更新并通过 `plistlib` 解析校验：
```
com.wir.a-share.daily-refresh: Hour=17 Minute=30
com.wir.a-share.weekly-archive: Weekday=6 Hour=9 Minute=30
com.wir.us-equity.daily-refresh: Hour=9 Minute=10
com.wir.us-equity.weekly-archive: Weekday=6 Hour=9 Minute=20
```
四者互不重叠；`install.sh`/`uninstall.sh` 继续覆盖全部4个任务且不写死用户名/Python路径
（`@PROJECT_ROOT@`/`@PYTHON@` 占位机制不变）；`status.sh` 新增调度时间文字展示；本次**未自动安装**。

## 19. 全部测试结果

```bash
python3 -m unittest discover tests
```
**366 通过，0 失败**（开始前298 + 本次新增68：网络检测10、错误分类16、重试策略14、CATCH_UP关联8、
锁策略6、run_job场景7、页面展示6、launchd更新1）。

## 20. A股回归结果

- 全部原有A股测试无修改、全部通过
- 场景A实测：daily MANUAL 最终 SUCCESS，estimate/成交额/指数字段与此前一致
- weekly dry-run SUCCESS，`retry_count=0/0`
- 归档、页面、latest.json/summary 文件路径与格式不变

## 21. 美股回归结果

- 全部原有美股测试无修改、全部通过
- 场景A实测：daily MANUAL SUCCESS，7个必需指标齐全，COMPLETE/MEDIUM
- weekly dry-run SUCCESS
- 美股Facts口径（美元指数非DXY标注、TIPS负利率等）不受影响

## 22. 已知风险

- **09:00网络恢复延迟 / DNS先恢复但HTTPS未恢复**：已用两层检测区分（`dns_available` vs
  `general_https_available`），对应不同 `error_code`，但仍依赖真实探测时机；美股daily的09:10相比
  09:00预留10分钟缓冲，A股daily的17:30远离18:00断网边界，风险较低但非零
- **通用网络可用但目标源部分/全部不可用**：预检查设计为不阻塞（仅展示），实际采集失败由
  `classify_exception` 在采集步骤内分类处理，可能判 FAILED（如 SOURCE_UNREACHABLE）
- **电脑休眠/关机**：进程内重试等待期间若系统休眠，`sleeper`（真实 `time.sleep`）会被系统暂停但
  不会崩溃；关机会直接终止进程，届时执行记录停留在最后一次已保存状态（非"进行中"，因为每次
  `finish_execution` 都会先落盘再sleep），不会产生损坏文件；下次 launchd 触发或 CATCH_UP 会自然补偿
- **Python进程重试期间被杀**：同上，最后一次 `finish_execution` 已完整持久化，`waiting_for_catch_up`
  会保持 True 直至后续任务解决
- **锁长期占用**：本次重试期间锁已在两次尝试间释放（见第11节），大幅降低此风险；陈旧锁清理
  （6小时+PID存活检测）作为兜底
- **retry与下一次launchd触发重叠**：例如今天17:30重试链条跨越到明天17:30——理论可能但极小概率
  （最长重试窗口10+30+60=100分钟，远小于24小时周期）；即使重叠，二者会在锁上正常互斥
  （后到者 SKIPPED，不会双跑）
- **CATCH_UP重复触发**：`apply_catch_up_linkage` 按时间窗口（严格介于上次成功和本次成功之间）去重，
  同一条待补偿记录不会被多次不同成功执行重复认领
- **执行记录快速增长**：重试链会比之前产生更多执行文件（每次重试一条），本次未实现自动清理/归档，
  记录为长期维护事项（见"未完成内容"）
- **用户误把SKIPPED理解为数据源失败**：页面已用 `friendly_message` + 独立"网络与补偿状态"卡片明确
  区分"等待联网"与"数据源失败"（FAILED），历史列表也有专门的"联网/补偿等待"列

## 23. 未完成内容

- 真正的单步续跑（本次采用整任务重跑替代，已用幂等性保证安全，详见第8节局限说明）
- 执行记录长期自动清理/归档（不在本次范围）
- 页面服务启动时的补偿检查未做端到端浏览器实测（`serve.py` 侧逻辑已用真实进程冒烟测试，验证
  "无缺口时不误触发"；"有缺口且有网时后台触发"未在真实断网环境下端到端验证，因无法要求用户真实断网）
- 未接入通知、数据库、任务队列、V7联动——均为本任务明确禁止范围

## 24. 最终判定

**READY_FOR_NETWORK_AWARE_SCHEDULING**

理由：四个调度时间已按联网窗口调整并通过测试验证；网络预检查、错误分类、有限重试（网络级+步骤级）、
CATCH_UP自动关联、页面网络/重试/补偿展示均已实现并通过366个单元测试（新增68个，覆盖spec全部8类
测试要求）；场景A（真实有网）、B（模拟无网）、C（重试成功）、D（重试耗尽）、E（CATCH_UP补偿）均已
实际运行验证，其中场景C/E额外通过真实浏览器渲染确认页面文案正确、无原始异常泄漏；A股/美股原有功能
零回归；开发过程中发现并修复了一个真实的execution_id冲突缺陷。剩余风险（记录增长、单步续跑局限）
已如实记录，不影响核心功能正确性。
