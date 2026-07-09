#!/bin/sh
set -eu

echo "调度时间（Asia/Shanghai）："
echo "  com.wir.a-share.daily-refresh     每天 17:30"
echo "  com.wir.a-share.weekly-archive    每周六 09:30"
echo "  com.wir.us-equity.daily-refresh   每天 09:10"
echo "  com.wir.us-equity.weekly-archive  每周六 09:20"
echo ""
echo "launchd 加载状态："
launchctl list | grep 'com.wir.a-share.daily-refresh' || echo 'com.wir.a-share.daily-refresh not loaded'
launchctl list | grep 'com.wir.a-share.weekly-archive' || echo 'com.wir.a-share.weekly-archive not loaded'
launchctl list | grep 'com.wir.us-equity.daily-refresh' || echo 'com.wir.us-equity.daily-refresh not loaded'
launchctl list | grep 'com.wir.us-equity.weekly-archive' || echo 'com.wir.us-equity.weekly-archive not loaded'
