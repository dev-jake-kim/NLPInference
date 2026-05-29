#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -f .env ]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

export CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES:-0}"
export OLLAMA_HOST="${OLLAMA_HOST:-127.0.0.1:11434}"
export OLLAMA_CONTEXT_LENGTH="${OLLAMA_CONTEXT_LENGTH:-8192}"
export OLLAMA_NUM_PARALLEL="${OLLAMA_NUM_PARALLEL:-1}"
export OLLAMA_MAX_LOADED_MODELS="${OLLAMA_MAX_LOADED_MODELS:-1}"
export OLLAMA_SCHED_SPREAD="${OLLAMA_SCHED_SPREAD:-0}"

OLLAMA_BIND="${OLLAMA_HOST#http://}"
OLLAMA_BIND="${OLLAMA_BIND#https://}"
OLLAMA_HOSTNAME="${OLLAMA_BIND%:*}"
OLLAMA_PORT="${OLLAMA_BIND##*:}"

if python3 - "$OLLAMA_HOSTNAME" "$OLLAMA_PORT" <<'PY'
import socket, sys
host, port = sys.argv[1], int(sys.argv[2])
with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
    s.settimeout(0.2)
    sys.exit(0 if s.connect_ex((host, port)) == 0 else 1)
PY
then
  echo "Ollama is already running on ${OLLAMA_HOST}."
  echo "Start the API server with:  scripts/run_server.sh"
  exit 1
fi

exec ollama serve
