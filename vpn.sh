#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUTPUT_DIR="$ROOT_DIR/output"
PID_FILE="$OUTPUT_DIR/mihomo.pid"
LOG_FILE="$OUTPUT_DIR/mihomo.log"

MIHOMO_BIN="$(command -v mihomo || true)"
if [[ -z "$MIHOMO_BIN" && -x "/opt/homebrew/bin/mihomo" ]]; then
  MIHOMO_BIN="/opt/homebrew/bin/mihomo"
fi

require_mihomo() {
  if [[ -z "$MIHOMO_BIN" ]]; then
    echo "Error: 'mihomo' is not installed. Install it via Homebrew:"
    echo "  brew install mihomo"
    exit 1
  fi
}

cmd="${1:-help}"
flag="${2:-}"

case "$cmd" in
  start)
    require_mihomo
    if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
      echo "Rick Rely VPN is already running (PID $(cat "$PID_FILE"))."
      exit 0
    fi

    if [[ "$flag" == "--proxy" ]]; then
      CFG="${3:-$OUTPUT_DIR/mihomo-proxy-only.yaml}"
      if [[ ! -f "$CFG" ]]; then
        echo "Config not found: $CFG. Run 'python3 setup.py' first."
        exit 1
      fi
      nohup "$MIHOMO_BIN" -d "$OUTPUT_DIR" -f "$CFG" >"$LOG_FILE" 2>&1 &
      echo $! >"$PID_FILE"
      sleep 1
      if ! kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
        rm -f "$PID_FILE"
        tail -n 5 "$LOG_FILE" >&2
        exit 1
      fi
      echo "Started Rick Rely (HTTP/SOCKS5 proxy on 127.0.0.1:7890, PID $(cat "$PID_FILE"))."
    else
      CFG="$OUTPUT_DIR/mihomo-config.yaml"
      if [[ ! -f "$CFG" ]]; then
        echo "Config not found: $CFG. Run 'python3 setup.py' first."
        exit 1
      fi
      echo "Starting Rick Rely in macOS TUN mode (sudo required)..."
      sudo bash -c "nohup '$MIHOMO_BIN' -d '$OUTPUT_DIR' -f '$CFG' >'$LOG_FILE' 2>&1 & echo \$! >'$PID_FILE'"
      sleep 2
      echo "Started Rick Rely TUN VPN (PID $(cat "$PID_FILE"))."
    fi
    ;;

  stop)
    if [[ -f "$PID_FILE" ]]; then
      PID="$(cat "$PID_FILE")"
      if kill -0 "$PID" 2>/dev/null; then
        kill "$PID" 2>/dev/null || sudo kill "$PID" 2>/dev/null || true
        echo "Stopped Rick Rely (PID $PID)."
      else
        echo "Process $PID is not running."
      fi
      rm -f "$PID_FILE"
    else
      echo "Rick Rely is not running."
    fi
    ;;

  status)
    if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
      echo "Rick Rely is RUNNING (PID $(cat "$PID_FILE"))."
    else
      echo "Rick Rely is STOPPED."
    fi
    ;;

  test)
    echo "Testing connection via 127.0.0.1:7890..."
    curl -sS --max-time 10 -x http://127.0.0.1:7890 https://httpbin.org/ip
    echo ""
    ;;

  *)
    echo "Usage: ./vpn.sh {start [--proxy] | stop | status | test}"
    exit 1
    ;;
esac
