#!/usr/bin/env bash
set -euo pipefail

log() {
  printf '[start.sh] %s\n' "$*"
}

die() {
  printf '[start.sh] ERROR: %s\n' "$*" >&2
  exit 1
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if command -v conda >/dev/null 2>&1; then
  CONDA_BIN="$(command -v conda)"
elif [[ -x "/opt/miniconda3/condabin/conda" ]]; then
  CONDA_BIN="/opt/miniconda3/condabin/conda"
else
  die "conda not found. Please install Anaconda/Miniconda and retry."
fi

if [[ ! -f "requirements.txt" ]]; then
  die "requirements.txt not found in repo root."
fi

CONDA_ENV_NAME="devops-control-plane"
RUNTIME_DIR="$SCRIPT_DIR/.run"
PID_FILE="$RUNTIME_DIR/devops-control-plane.pid"

wait_for_exit() {
  local pid="$1"
  local attempts=20
  while (( attempts > 0 )); do
    if ! kill -0 "$pid" 2>/dev/null; then
      return 0
    fi
    sleep 0.5
    attempts=$((attempts - 1))
  done
  return 1
}

stop_pid() {
  local pid="$1"
  local label="$2"
  if [[ -z "$pid" || "$pid" == "$$" ]] || ! kill -0 "$pid" 2>/dev/null; then
    return 0
  fi

  log "Stopping previous $label process (pid=$pid) ..."
  kill -TERM "$pid" 2>/dev/null || true
  if ! wait_for_exit "$pid"; then
    log "$label process did not stop in time; forcing it to exit"
    kill -KILL "$pid" 2>/dev/null || true
    wait_for_exit "$pid" || true
  fi
}

stop_matching_processes() {
  local label="$1"
  local pattern="$2"
  local pids
  pids="$(pgrep -u "$(id -u)" -f "$pattern" 2>/dev/null || true)"
  for pid in $pids; do
    stop_pid "$pid" "$label"
  done
}

cleanup_previous_processes() {
  mkdir -p "$RUNTIME_DIR"

  if [[ -f "$PID_FILE" ]]; then
    local previous_pid
    previous_pid="$(tr -cd '0-9' < "$PID_FILE")"
    stop_pid "$previous_pid" "process manager"
    rm -f "$PID_FILE"
  fi

  # Compatibility cleanup for instances started before the PID file existed,
  # or whose parent process was killed before it could reap its children.
  stop_matching_processes "process manager" 'python.*-m app\.process_manager'
  stop_matching_processes "Celery worker/beat" 'python.*-m celery -A app\.celery_app:celery_app worker'
  stop_matching_processes "Uvicorn" 'python.*-m uvicorn app\.main:app'
}

if ! "$CONDA_BIN" env list | grep -q "^$CONDA_ENV_NAME\s"; then
  log "Creating conda environment $CONDA_ENV_NAME with Python 3.11 ..."
  "$CONDA_BIN" create -n "$CONDA_ENV_NAME" python=3.11 -y
else
  log "Using existing conda environment $CONDA_ENV_NAME"
fi

log "Activating conda environment $CONDA_ENV_NAME ..."
source "$("$CONDA_BIN" info --base)/etc/profile.d/conda.sh"
conda activate "$CONDA_ENV_NAME"

log "Installing dependencies ..."
python -m pip install --upgrade pip >/dev/null
python -m pip install -r requirements.txt

if command -v docker-compose >/dev/null 2>&1; then
  if [[ -f "docker-compose-dev.yml" ]]; then
    log "Starting development docker services with docker-compose-dev.yml ..."
    docker-compose -f docker-compose-dev.yml up -d
  else
    log "docker-compose-dev.yml not found, skip starting docker services"
  fi
elif command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
  if [[ -f "docker-compose-dev.yml" ]]; then
    log "Starting development docker services with docker-compose-dev.yml ..."
    docker compose -f docker-compose-dev.yml up -d
  else
    log "docker-compose-dev.yml not found, skip starting docker services"
  fi
else
  log "docker-compose or docker compose not found, skip starting docker services"
fi

if [[ ! -f ".env" ]]; then
  if [[ -f ".env.example" ]]; then
    log "Creating .env from .env.example (will not overwrite an existing .env)"
    cp ".env.example" ".env"
  else
    log "No .env or .env.example found. Continuing without .env."
  fi
fi

if [[ -f ".env" ]]; then
  set -a
  source ".env"
  set +a
fi

PORT="${PORT:-8000}"

if [[ -d "frontend" ]]; then
  if command -v npm >/dev/null 2>&1; then
    pushd frontend >/dev/null
    if [[ ! -d "node_modules" ]]; then
      log "Installing frontend dependencies ..."
      npm install --no-audit --no-fund --loglevel=error
    fi
    log "Building console and documentation sites ..."
    npm run build
    popd >/dev/null
  else
    log "npm not found, skip frontend build (将使用已有的控制台和文档站构建产物)"
  fi
fi

log "Cleaning up previous API and task worker processes ..."
cleanup_previous_processes

printf '%s\n' "$$" > "$PID_FILE"
log "Starting API and task worker on http://127.0.0.1:${PORT}/"
export UVICORN_RELOAD=1
exec python -m app.process_manager
