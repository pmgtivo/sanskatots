#!/usr/bin/env bash
# Keep Inventory Hub running in the background on this Mac: starts when you log in, restarts if it stops,
# and is reachable from your other laptop on the same Wi-Fi. No sign-in by default (trusted home network);
# run `INVENTORY_AUTH=1 service.sh install` to require the access key.
#
#   service.sh install     set it up and start it (safe to run again after updating the code)
#   service.sh status      is it running, and which addresses can open it
#   service.sh restart     restart it
#   service.sh logs        follow the log
#   service.sh key         show the access key (only needed when INVENTORY_AUTH=1; also in the app: Settings)
#   service.sh uninstall   stop it and remove it from the background
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$HERE/../.." && pwd)"
PY="$REPO_ROOT/.venv/bin/python"
LABEL="com.sanskatots.inventory-hub"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"
PORT="${INVENTORY_PORT:-8778}"
AUTH="${INVENTORY_AUTH:-0}"
LOG_DIR="$HERE/data/logs"
LOG="$LOG_DIR/server.log"

need_mac() {
  if [[ "$(uname)" != "Darwin" ]]; then
    echo "service.sh sets up a macOS background service (launchd). On this system start the app with run.sh." >&2
    exit 1
  fi
}

ensure_env() {
  if [[ ! -x "$PY" ]]; then
    echo "Creating virtualenv at $REPO_ROOT/.venv"
    python3 -m venv "$REPO_ROOT/.venv"
  fi
  if ! "$PY" -c 'import fastapi, uvicorn, openpyxl' >/dev/null 2>&1; then
    echo "Installing Inventory Hub dependencies..."
    "$PY" -m pip install --quiet --upgrade pip
    "$PY" -m pip install --quiet -r "$HERE/requirements.txt"
  fi
}

http_code() { curl -s -o /dev/null -m 3 -w '%{http_code}' "http://127.0.0.1:$PORT/api/health" 2>/dev/null || true; }

wait_until_up() {
  for _ in $(seq 1 30); do
    code="$(http_code)"
    [[ -n "$code" && "$code" != "000" ]] && return 0
    sleep 1
  done
  return 1
}

show_access() {
  (cd "$HERE" && INVENTORY_HOST=0.0.0.0 INVENTORY_PORT="$PORT" INVENTORY_AUTH="$AUTH" "$PY" -c '
from app import access
info = access.network_info()
print("Open it from any laptop on the same Wi-Fi:")
for u in info["urls"]:
    print("   " + u)
if access.auth_enabled():
    print("Browser sign-in: leave the user name empty (or anything) and use the access key as the password.")
    print("Access key: " + access.get_key() + "   (also in the app: Settings)")
else:
    print("No sign-in needed: anyone on this Wi-Fi can open it. To require a key: INVENTORY_AUTH=1 service.sh install")
')
}

case "${1:-}" in
  install)
    need_mac
    ensure_env
    mkdir -p "$LOG_DIR" "$HOME/Library/LaunchAgents"
    # caffeinate keeps the Mac awake while it is plugged in (-s) and stops idle sleep (-i), so the server stays reachable
    cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/caffeinate</string><string>-i</string><string>-s</string>
    <string>$HERE/run.sh</string>
  </array>
  <key>WorkingDirectory</key><string>$HERE</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>INVENTORY_HOST</key><string>0.0.0.0</string>
    <key>INVENTORY_AUTH</key><string>$AUTH</string>
    <key>INVENTORY_PORT</key><string>$PORT</string>
    <key>INVENTORY_NO_BROWSER</key><string>1</string>
    <key>INVENTORY_QUIET</key><string>1</string>
    <key>PATH</key><string>/usr/bin:/bin:/usr/sbin:/sbin:/usr/local/bin:/opt/homebrew/bin</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>10</integer>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
EOF
    launchctl bootout "$DOMAIN/$LABEL" >/dev/null 2>&1 || true
    for _ in $(seq 1 20); do  # wait until the old job is really gone, or bootstrap can fail with an I/O error
      launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1 || break
      sleep 0.5
    done
    loaded=0
    for _ in 1 2 3 4 5; do
      if launchctl bootstrap "$DOMAIN" "$PLIST" >/dev/null 2>&1; then loaded=1; break; fi
      sleep 1
    done
    [[ "$loaded" == 1 ]] || launchctl bootstrap "$DOMAIN" "$PLIST"   # last try, showing the real error
    launchctl enable "$DOMAIN/$LABEL" >/dev/null 2>&1 || true
    launchctl kickstart -k "$DOMAIN/$LABEL" >/dev/null 2>&1 || true
    if wait_until_up; then
      echo "Inventory Hub is running in the background (it starts at login and restarts if it stops)."
      show_access
      echo
      echo "Keep the Mac plugged in. It sleeps when the lid is closed (unless an external display is connected),"
      echo "and then the other laptop cannot reach it. If macOS asks 'allow incoming connections' for Python, click Allow."
    else
      echo "It did not start. Last log lines:" >&2
      tail -n 20 "$LOG" >&2 || true
      exit 1
    fi
    ;;
  uninstall)
    need_mac
    launchctl bootout "$DOMAIN/$LABEL" >/dev/null 2>&1 || true
    rm -f "$PLIST"
    echo "Stopped and removed. Your data in $HERE/data is untouched."
    ;;
  restart)
    need_mac
    launchctl kickstart -k "$DOMAIN/$LABEL"
    wait_until_up && echo "Restarted." || { echo "Did not come back; see: $0 logs" >&2; exit 1; }
    ;;
  status)
    need_mac
    if launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1; then
      launchctl print "$DOMAIN/$LABEL" | grep -E '^\s*(state|pid|last exit code) =' || true
      code="$(http_code)"
      if [[ -n "$code" && "$code" != "000" ]]; then echo "Answering on port $PORT."; else echo "Registered but not answering yet."; fi
      show_access
    else
      echo "Not installed. Run: $0 install"
    fi
    ;;
  logs)
    mkdir -p "$LOG_DIR"; touch "$LOG"
    tail -n 50 -f "$LOG"
    ;;
  key)
    ensure_env
    (cd "$HERE" && "$PY" -c 'from app import access; print(access.get_key())')
    ;;
  *)
    sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'
    exit 1
    ;;
esac
