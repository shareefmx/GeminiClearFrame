#!/usr/bin/env bash
set -euo pipefail

# Resolve repository root even when invoked via symlink (e.g. ~/.local/bin/medialens)
SOURCE="${BASH_SOURCE[0]}"
while [ -L "$SOURCE" ]; do
  LINK_DIR="$(cd -P "$(dirname "$SOURCE")" >/dev/null 2>&1 && pwd)"
  TARGET="$(readlink "$SOURCE")"
  if [[ "$TARGET" != /* ]]; then
    SOURCE="$LINK_DIR/$TARGET"
  else
    SOURCE="$TARGET"
  fi
done
ROOT_DIR="$(cd -P "$(dirname "$SOURCE")" >/dev/null 2>&1 && pwd)"

BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
VENV_DIR="${MEDIALENS_VENV:-$ROOT_DIR/.venv}"
BIN_DIR="${MEDIALENS_BIN_DIR:-$HOME/.local/bin}"

BACKEND_PORT="${MEDIALENS_BACKEND_PORT:-8000}"
FRONTEND_PORT="${MEDIALENS_FRONTEND_PORT:-5173}"
BACKEND_PORT_EXPLICIT=0
FRONTEND_PORT_EXPLICIT=0
AUTO_OPEN=1

usage() {
  cat <<'EOF'
MediaLens CLI Launcher

Usage:
  medialens                     Start backend + frontend and open the web UI
  medialens install             Install global 'medialens' command in ~/.local/bin
  medialens --no-open           Start backend + frontend without opening a browser
  medialens --backend-port N    Use a specific backend port (default: 8000)
  medialens --frontend-port N   Use a specific frontend port (default: 5173)
  medialens --help              Show this help message
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    install)
      exec "$ROOT_DIR/scripts/install-cli.sh" "${@:2}"
      ;;
    --no-open)
      AUTO_OPEN=0
      shift
      ;;
    --backend-port)
      [ "$#" -ge 2 ] || { echo "Error: --backend-port requires a value" >&2; exit 2; }
      BACKEND_PORT="$2"
      BACKEND_PORT_EXPLICIT=1
      shift 2
      ;;
    --frontend-port)
      [ "$#" -ge 2 ] || { echo "Error: --frontend-port requires a value" >&2; exit 2; }
      FRONTEND_PORT="$2"
      FRONTEND_PORT_EXPLICIT=1
      shift 2
      ;;
    -h|--help|help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

# Ensure Node/npm from nvm is available even in non-interactive shells
if ! command -v npm >/dev/null 2>&1 && [ -s "${NVM_DIR:-$HOME/.nvm}/nvm.sh" ]; then
  # shellcheck disable=SC1091
  . "${NVM_DIR:-$HOME/.nvm}/nvm.sh"
fi

if ! command -v npm >/dev/null 2>&1; then
  echo "Error: npm was not found on PATH. Install Node.js 22+ first." >&2
  exit 1
fi

find_python() {
  if [ -x "$VENV_DIR/bin/python" ]; then
    echo "$VENV_DIR/bin/python"
    return
  fi
  for cand in python3.12 python3 python; do
    if command -v "$cand" >/dev/null 2>&1; then
      echo "$(command -v "$cand")"
      return
    fi
  done
  return 1
}

if [ ! -x "$VENV_DIR/bin/python" ]; then
  SYS_PY="$(find_python || true)"
  if [ -z "$SYS_PY" ]; then
    echo "Error: Python 3.12+ not found. Install Python 3.12+ first." >&2
    exit 1
  fi
  echo "[MediaLens] Creating virtual environment at $VENV_DIR..."
  "$SYS_PY" -m venv "$VENV_DIR"
  "$VENV_DIR/bin/python" -m pip install --upgrade pip
  "$VENV_DIR/bin/pip" install -r "$BACKEND_DIR/requirements.txt"
fi

PYTHON_BIN="$VENV_DIR/bin/python"

if [ ! -d "$FRONTEND_DIR/node_modules" ]; then
  echo "[MediaLens] Installing frontend dependencies..."
  (cd "$FRONTEND_DIR" && npm ci)
fi

is_port_busy() {
  local port="$1"
  "$PYTHON_BIN" - "$port" <<'PY'
import socket, sys
port = int(sys.argv[1])
with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
    sys.exit(0 if s.connect_ex(("127.0.0.1", port)) == 0 else 1)
PY
}

pick_free_port() {
  local port="$1"
  local limit=$((port + 25))
  while [ "$port" -le "$limit" ]; do
    if ! is_port_busy "$port"; then
      echo "$port"
      return 0
    fi
    port=$((port + 1))
  done
  return 1
}

if is_port_busy "$BACKEND_PORT"; then
  if [ "$BACKEND_PORT_EXPLICIT" -eq 1 ]; then
    echo "Error: Backend port $BACKEND_PORT is already in use." >&2
    exit 1
  fi
  NEXT_PORT="$(pick_free_port $((BACKEND_PORT + 1)))"
  echo "[MediaLens] Port $BACKEND_PORT is busy; using backend port $NEXT_PORT."
  BACKEND_PORT="$NEXT_PORT"
fi

if is_port_busy "$FRONTEND_PORT"; then
  if [ "$FRONTEND_PORT_EXPLICIT" -eq 1 ]; then
    echo "Error: Frontend port $FRONTEND_PORT is already in use." >&2
    exit 1
  fi
  NEXT_PORT="$(pick_free_port $((FRONTEND_PORT + 1)))"
  echo "[MediaLens] Port $FRONTEND_PORT is busy; using frontend port $NEXT_PORT."
  FRONTEND_PORT="$NEXT_PORT"
fi

BACKEND_URL="http://127.0.0.1:${BACKEND_PORT}"
FRONTEND_URL="http://127.0.0.1:${FRONTEND_PORT}"

BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
  trap - INT TERM EXIT
  echo ""
  echo "[MediaLens] Stopping backend and frontend..."
  for pid in "$FRONTEND_PID" "$BACKEND_PID"; do
    if [ -n "$pid" ] && kill -0 "$pid" >/dev/null 2>&1; then
      kill -TERM "$pid" >/dev/null 2>&1 || true
    fi
  done
  sleep 0.5
  for pid in "$FRONTEND_PID" "$BACKEND_PID"; do
    if [ -n "$pid" ] && kill -0 "$pid" >/dev/null 2>&1; then
      kill -KILL "$pid" >/dev/null 2>&1 || true
    fi
  done
  wait >/dev/null 2>&1 || true
}

on_signal() {
  cleanup
  exit 0
}

trap cleanup EXIT
trap on_signal INT TERM

echo "[MediaLens] Ensuring database schema is up to date..."
(
  cd "$BACKEND_DIR"
  "$PYTHON_BIN" - <<'PY'
import subprocess, sys
from sqlalchemy import inspect, text
from app.core.config import get_settings
from app.models.db import get_engine, init_db

settings = get_settings()
engine = get_engine(settings)
insp = inspect(engine)
tables = set(insp.get_table_names())

current_ver = None
if "alembic_version" in tables:
    with engine.connect() as conn:
        current_ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()

if "jobs" in tables and not current_ver:
    init_db(settings)
    subprocess.run([sys.executable, "-m", "alembic", "stamp", "head"], check=True)
else:
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
PY
)

echo "[MediaLens] Starting FastAPI backend on $BACKEND_URL ..."
(
  cd "$BACKEND_DIR"
  export PROVLOG_CORS_ORIGINS="[\"http://127.0.0.1:${FRONTEND_PORT}\",\"http://localhost:${FRONTEND_PORT}\"]"
  exec "$PYTHON_BIN" -m uvicorn app.main:app --host 127.0.0.1 --port "$BACKEND_PORT"
) &
BACKEND_PID=$!

for _ in $(seq 1 60); do
  if ! kill -0 "$BACKEND_PID" >/dev/null 2>&1; then
    echo "Error: Backend exited unexpectedly during startup." >&2
    exit 1
  fi
  if curl -sf "${BACKEND_URL}/api/health" >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done

if ! curl -sf "${BACKEND_URL}/api/health" >/dev/null 2>&1; then
  echo "Error: Backend failed to respond on ${BACKEND_URL}/api/health" >&2
  exit 1
fi

echo "[MediaLens] Starting Vite frontend on $FRONTEND_URL ..."
(
  cd "$FRONTEND_DIR"
  export MEDIALENS_API_URL="$BACKEND_URL"
  exec "$FRONTEND_DIR/node_modules/.bin/vite" --host 127.0.0.1 --port "$FRONTEND_PORT" --strictPort
) &
FRONTEND_PID=$!

for _ in $(seq 1 60); do
  if ! kill -0 "$FRONTEND_PID" >/dev/null 2>&1; then
    echo "Error: Frontend exited unexpectedly during startup." >&2
    exit 1
  fi
  if curl -sf "${FRONTEND_URL}/" >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done

if ! curl -sf "${FRONTEND_URL}/" >/dev/null 2>&1; then
  echo "Error: Frontend failed to respond on ${FRONTEND_URL}/" >&2
  exit 1
fi

echo ""
echo "=================================================="
echo "  MediaLens is running!"
echo "  Frontend : ${FRONTEND_URL}"
echo "  Backend  : ${BACKEND_URL}/docs"
echo "  Health   : ${BACKEND_URL}/api/health"
echo "  Press Ctrl+C to stop both services."
echo "=================================================="
echo ""

if [ "$AUTO_OPEN" -eq 1 ]; then
  if command -v open >/dev/null 2>&1; then
    open "$FRONTEND_URL" >/dev/null 2>&1 || true
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$FRONTEND_URL" >/dev/null 2>&1 || true
  fi
fi

# Monitor both child processes cleanly across Bash 3.2 (macOS) and Bash 5+
while kill -0 "$BACKEND_PID" >/dev/null 2>&1 && kill -0 "$FRONTEND_PID" >/dev/null 2>&1; do
  sleep 1
done

echo "[MediaLens] A service process exited unexpectedly." >&2
exit 1
