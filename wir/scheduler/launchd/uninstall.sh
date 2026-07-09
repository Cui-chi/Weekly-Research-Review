#!/bin/sh
set -eu

LAUNCH_DIR="$HOME/Library/LaunchAgents"

uninstall_one() {
  name="$1"
  dst="$LAUNCH_DIR/$name.plist"
  if [ -f "$dst" ]; then
    launchctl unload "$dst" >/dev/null 2>&1 || true
    rm -f "$dst"
  fi
}

uninstall_one com.wir.a-share.daily-refresh
uninstall_one com.wir.a-share.weekly-archive
uninstall_one com.wir.us-equity.daily-refresh
uninstall_one com.wir.us-equity.weekly-archive

echo "Uninstalled WIR launchd jobs"

