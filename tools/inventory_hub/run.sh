#!/usr/bin/env bash
# Start Inventory Hub: sets up the venv if needed, installs deps once, opens the browser.
#   run.sh                              this computer only      (http://127.0.0.1:8778)
#   INVENTORY_HOST=0.0.0.0 run.sh       reachable on your Wi-Fi (add INVENTORY_AUTH=1 to require the access key)
# For an always-on background service use service.sh instead.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$HERE/../.." && pwd)"
VENV="$REPO_ROOT/.venv"
PORT="${INVENTORY_PORT:-8778}"
HOST="${INVENTORY_HOST:-127.0.0.1}"
export INVENTORY_PORT="$PORT" INVENTORY_HOST="$HOST"

if [[ ! -x "$VENV/bin/python" ]]; then
  echo "Creating virtualenv at $VENV"
  python3 -m venv "$VENV"
fi
PY="$VENV/bin/python"

if ! "$PY" -c 'import fastapi, uvicorn, openpyxl' >/dev/null 2>&1; then
  echo "Installing Inventory Hub dependencies..."
  "$PY" -m pip install --quiet --upgrade pip
  "$PY" -m pip install --quiet -r "$HERE/requirements.txt"
fi

URL="http://127.0.0.1:$PORT"
if [[ "${INVENTORY_NO_BROWSER:-}" != "1" ]]; then
  ( sleep 2; command -v open >/dev/null && open "$URL" ) &
fi

echo "Inventory Hub -> $URL   (listening on $HOST; Ctrl-C to stop)"
cd "$HERE"
exec "$PY" -m uvicorn app.main:app --host "$HOST" --port "$PORT" ${INVENTORY_RELOAD:+--reload} ${INVENTORY_QUIET:+--no-access-log}
