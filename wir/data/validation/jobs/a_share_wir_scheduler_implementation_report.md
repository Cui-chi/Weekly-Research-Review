# A股 WIR 本地定时任务与运行状态实施报告

- 生成时间：2026-07-08T17:12:00+08:00
- 系统时区假设：macOS 本地时区按 Asia/Shanghai 运行；任务记录全部写入带时区 ISO 8601 时间。

## 1. 开始前测试状态

- 命令：`python3 -m unittest discover tests`
- 结果：实际跑到 185 个测试，30 个错误。
- 原因：当前 Python 3.7 不支持 `date.fromisocalendar`，错误集中在 `wir/scripts/module_facts/time_utils.py`。
- 处理：改为 Python 3.7 兼容的 ISO week 起止日期计算。

## 2. 新增和修改文件

- 新增：`wir/scripts/jobs/` 执行记录、状态规则、步骤运行、锁、catch-up、daily/weekly入口。
- 新增：`wir/scheduler/launchd/` launchd plist模板与安装/卸载/status脚本。
- 新增：`wir/data/jobs/executions/`、`summaries/`、`latest.json`、`scheduler/`。
- 新增：`tests/jobs/`、`tests/scheduler/`、`tests/web_data/test_automation_adapter.py`。
- 修改：`wir/web/data_adapter/builder.py` 增加 automation ViewModel。
- 修改：`wir/web/assets/app.js` 增加自动化运行状态、步骤详情、历史任务列表、失败提示。
- 修改：`wir/scripts/valuation/parsers.py` 保守跳过当日尚未发布的空 PE TTM 行。

## 3. 任务类型

- `A_SHARE_DAILY_REFRESH`
- `A_SHARE_WEEKLY_ARCHIVE`

支持触发类型：`SCHEDULED`、`MANUAL`、`CATCH_UP`、`RETRY`。

## 4. 状态模型

任务状态：`RUNNING`、`SUCCESS`、`PARTIAL_SUCCESS`、`FAILED`、`SKIPPED`。

步骤状态：`PENDING`、`RUNNING`、`SUCCESS`、`WARNING`、`FAILED`、`SKIPPED`。

退出码：`SUCCESS=0`、`FAILED=1`、`PARTIAL_SUCCESS=2`、`SKIPPED=3`。

## 5. 执行记录目录

- 执行明细：`wir/data/jobs/executions/{execution_id}.json`
- 最新状态：`wir/data/jobs/latest.json`
- 周度摘要：`wir/data/jobs/summaries/{week_id}.json`
- 锁文件：`wir/data/jobs/scheduler/a_share_wir.lock`

所有 JSON 使用临时文件 + `os.replace` 原子写入。

## 6. daily任务实际执行结果

- 命令：`python3 -m wir.scripts.jobs.run --job A_SHARE_DAILY_REFRESH --trigger MANUAL`
- 成功执行：`20260708T170337+0800-a-share-daily-refresh-manual`
- 状态：`SUCCESS`
- exit_code：`0`
- 最新交易日：`2026-07-08`
- 最新成交额日期：`2026-07-08`
- 最新估值日期：`2026-07-07`
- 模块完整度：`COMPLETE`
- 模块置信度：`MEDIUM`
- 页面数据：已生成 `wir/web/data/wir_data.json` 与 `wir/web/data/wir_data.js`

## 7. weekly任务dry-run结果

- 命令：`python3 -m wir.scripts.jobs.run --job A_SHARE_WEEKLY_ARCHIVE --trigger MANUAL --dry-run`
- 最终成功执行：`20260708T171143+0800-a-share-weekly-archive-manual`
- 状态：`SUCCESS`
- exit_code：`0`
- dry-run 不创建归档，`ARCHIVE` 步骤记录为 `SKIPPED`。
- 说明：dry-run 使用当前已成功 daily 产物验证周归档链路，不重复触发远程采集。

## 8. 补偿机制

- 入口：`python3 -m wir.scripts.jobs.run --job A_SHARE_DAILY_REFRESH --trigger CATCH_UP`
- 规则：比较 `latest.json` 最近成功执行和当前 Facts 最新日期；无缺口则 `SKIPPED`，有缺口则复用增量采集器一次补齐。
- 不按自然日逐天重跑，不伪造缺失交易日。

## 9. 任务锁实现

- 锁文件：`wir/data/jobs/scheduler/a_share_wir.lock`
- 锁内容：`pid`、`started_at`、`execution_id`
- 同一时间只允许一个 A股 WIR 任务运行。
- 活跃锁拒绝并写 `SKIPPED` 执行记录；陈旧锁会清理。

## 10. launchd配置路径

- `wir/scheduler/launchd/com.wir.a-share.daily-refresh.plist`
- `wir/scheduler/launchd/com.wir.a-share.weekly-archive.plist`
- `wir/scheduler/launchd/install.sh`
- `wir/scheduler/launchd/uninstall.sh`
- `wir/scheduler/launchd/status.sh`

plist 使用 `@PROJECT_ROOT@` 与 `@PYTHON@` 占位，安装时动态替换，不写死用户名。

## 11. 安装和卸载命令

安装：

```bash
sh wir/scheduler/launchd/install.sh
```

查看状态：

```bash
sh wir/scheduler/launchd/status.sh
```

卸载：

```bash
sh wir/scheduler/launchd/uninstall.sh
```

本任务未自动执行安装。

## 12. 页面新增区域

新增“自动化运行状态”模块，包含：

- 最近任务状态卡
- 步骤详情折叠表
- 最近20次历史任务列表
- 本周任务统计
- 最近失败但有旧成功数据时的顶部失败提示

页面仍只读取 `wir/web/data/wir_data.js`，不直接扫描执行记录目录。

## 13. 最近执行记录示例

- latest：`20260708T171143+0800-a-share-weekly-archive-manual`
- latest_status：`SUCCESS`
- latest_successful_execution_id：`20260708T171143+0800-a-share-weekly-archive-manual`
- latest_failed_execution_id：`20260708T170533+0800-a-share-weekly-archive-manual`

失败记录保留；最近成功引用不会被失败覆盖。

## 14. 最近失败时页面行为

当 `latest_status=FAILED` 且存在 `latest_successful_execution_id` 时，页面顶部显示：

`最近刷新失败，当前继续展示上一次成功数据。`

同时展示失败时间、最近成功时间、失败步骤和步骤错误详情。不会删除旧 Facts，也不会把旧数据冒充为本次成功。

## 15. 所有测试结果

- 命令：`python3 -m unittest discover tests`
- 结果：`206` 个测试全部通过。

## 16. 已知风险

- Mac 关机或休眠会错过 launchd 执行时间，需要 CATCH_UP 补偿。
- launchd 不理解交易日，第一版按每天19:00和周六10:00触发。
- 网络断开、东方财富瞬时断连、交易所接口长时间无响应仍可能导致任务 FAILED。
- 估值按 T+1 规则更新，最新估值日期可能落后价格/成交额日期。
- 锁文件异常残留依赖陈旧锁判断；活跃进程误判风险很低但仍存在。
- 执行记录写到一半时页面适配层会跳过损坏记录，但需要定期清理长期日志。
- 部分周默认不正式归档，dry-run 不创建归档。
- 旧数据继续展示时必须依赖 latest.json 中的失败状态提示。

## 17. 未完成内容

- 未自动安装 launchd。
- 未接入通知。
- 未接入数据库、云端队列或分布式锁。
- 未扩展美股、黄金、宏观、AI分析。

## 18. 最终判定

**READY_FOR_SCHEDULED_WIR**

理由：daily 手动任务成功、weekly dry-run 成功、结构化执行记录/latest/周摘要/锁/launchd配置/页面状态展示均已实现，206 个测试全部通过；launchd 仅生成配置，等待用户手动安装。
