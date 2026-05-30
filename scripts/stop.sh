#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -f .env ]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

PORT="${SERVER_PORT:-9000}"
OLLAMA_BIND="${OLLAMA_HOST:-127.0.0.1:11434}"
OLLAMA_BIND="${OLLAMA_BIND#http://}"
OLLAMA_BIND="${OLLAMA_BIND#https://}"
OLLAMA_PORT="${OLLAMA_BIND##*:}"

stopped=0

# FastAPI server
pids=$(lsof -ti:"$PORT" 2>/dev/null || true)
if [ -n "$pids" ]; then
  echo "Stopping API server (port ${PORT}, PID ${pids})..."
  kill $pids
  stopped=$((stopped + 1))
else
  echo "API server not running on port ${PORT}."
fi

# Ollama
pids=$(lsof -ti:"$OLLAMA_PORT" 2>/dev/null || true)
if [ -n "$pids" ]; then
  echo "Stopping Ollama (port ${OLLAMA_PORT}, PID ${pids})..."
  kill $pids
  stopped=$((stopped + 1))
else
  echo "Ollama not running on port ${OLLAMA_PORT}."
fi

[ "$stopped" -gt 0 ] && echo "Done." || echo "Nothing to stop."
