#!/bin/bash
# WIR 页面本地服务器启动脚本
# Usage: bash wir/web/start_server.sh [port]

PORT=${1:-8742}
WEB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "WIR 页面正在启动..."
echo "访问地址: http://127.0.0.1:$PORT"
echo "按 Ctrl+C 停止服务器"
echo ""

cd "$WEB_DIR"
python3 -m http.server $PORT --bind 127.0.0.1
