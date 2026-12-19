#!/usr/bin/env bash
# ClutchIQ one-step setup for macOS / Linux.
#   ./setup.sh            quick build (150 most recent series, about 2 minutes) and start
#   ./setup.sh --full     full build (all 857 series, about 5-15 minutes) and start
#   PORT=8010 ./setup.sh  use another port
set -euo pipefail
cd "$(dirname "$0")"

LIMIT="--limit 150"
[ "${1:-}" = "--full" ] && LIMIT=""
PORT="${PORT:-8000}"
DATA="${STL_DATA_DIR:-../stl-hackathon-2026-grid-starter}"

fail() { echo; echo "ERROR: $*" >&2; exit 1; }

PY=""
for c in python3.13 python3.12 python3.11 python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then PY="$c"; break; fi
done
[ -n "$PY" ] || fail "Python 3.11 or newer is needed. Install it from https://www.python.org/downloads/ and run this script again."

[ -d "$DATA/val" ] || fail "GRID data not found at '$DATA'.
Clone it next to this folder:
  git clone https://github.com/cloud9esports/stl-hackathon-2026-grid-starter.git ../stl-hackathon-2026-grid-starter
or set STL_DATA_DIR to its path."
export STL_DATA_DIR="$DATA"

echo "[1/4] Virtual environment (.venv) with $($PY --version)"
[ -x .venv/bin/python ] || "$PY" -m venv .venv
echo "[2/4] Installing requirements (about 1-3 minutes the first time)"
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -r requirements.txt
echo "[3/4] Building the cache, map floor plans and the model ${LIMIT:-(full)}"
.venv/bin/python -m clutchiq.build $LIMIT

if .venv/bin/python -c "import socket,sys; s=socket.socket(); sys.exit(s.connect_ex(('127.0.0.1', int(sys.argv[1]))) != 0)" "$PORT"; then
  fail "Port $PORT is already in use (maybe ClutchIQ is already running). Stop it, or run: PORT=8010 ./setup.sh"
fi
echo "[4/4] Starting ClutchIQ on http://localhost:$PORT  (Ctrl+C to stop)"
PORT="$PORT" exec .venv/bin/python -m clutchiq
