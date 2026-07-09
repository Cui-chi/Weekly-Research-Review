# WIR launchd jobs

This directory contains user-level launchd templates for local macOS scheduling.

Install manually:

```bash
sh wir/scheduler/launchd/install.sh
```

Check status:

```bash
sh wir/scheduler/launchd/status.sh
```

Uninstall:

```bash
sh wir/scheduler/launchd/uninstall.sh
```

Schedules (Asia/Shanghai):

- `com.wir.a-share.daily-refresh`: every day at 17:30 (A股已收盘，仍在联网窗口内).
- `com.wir.a-share.weekly-archive`: Saturday at 09:30.
- `com.wir.us-equity.daily-refresh`: every day at 09:10 (联网恢复后10分钟缓冲，覆盖前一纽约交易日完整收盘数据).
- `com.wir.us-equity.weekly-archive`: Saturday at 09:20.

The job records use Asia/Shanghai ISO 8601 timestamps. The installer replaces
`@PROJECT_ROOT@` and `@PYTHON@` dynamically and does not require administrator
privileges.

## Network window

本机网络时间窗固定为每天 18:00 至次日 09:00 无网络（Asia/Shanghai）。四个调度时间均落在
联网窗口内，但真实联网状态仍以任务运行时的实际网络预检查为准，不仅依赖时间窗判断
（预检查逻辑见 `wir/scripts/jobs/network.py`，配置见 `wir/config/job_retry_policy.json`）。
若任务触发时网络仍不可用，任务不会判为失败：会记为 `SKIPPED`（`error_code=NETWORK_UNAVAILABLE`），
并按 10/30/60 分钟的延迟策略在进程内最多重试3次；重试仍未恢复则等待下次 CATCH_UP 补偿。

