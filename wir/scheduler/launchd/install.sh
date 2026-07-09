#!/bin/sh
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PROJECT_ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/../../.." && pwd)
PYTHON_BIN=${PYTHON_BIN:-$(command -v python3)}
LAUNCH_DIR="$HOME/Library/LaunchAgents"

mkdir -p "$LAUNCH_DIR" "$PROJECT_ROOT/wir/logs"

install_one() {
  name="$1"
  src="$SCRIPT_DIR/$name.plist"
  dst="$LAUNCH_DIR/$name.plist"
  tmp="$dst.tmp"
  sed -e "s|@PROJECT_ROOT@|$PROJECT_ROOT|g" -e "s|@PYTHON@|$PYTHON_BIN|g" "$src" > "$tmp"
  mv "$tmp" "$dst"
  launchctl unload "$dst" >/dev/null 2>&1 || true
  launchctl load "$dst"
}

install_one com.wir.a-share.daily-refresh
install_one com.wir.a-share.weekly-archive
install_one com.wir.us-equity.daily-refresh
install_one com.wir.us-equity.weekly-archive

echo "Installed WIR launchd jobs into $LAUNCH_DIR"

