#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -f .env ]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

MODEL="${LLM_MODEL:-qwen3:14b}"
OLLAMA_URL="${OLLAMA_BASE_URL:-http://127.0.0.1:11434}"
HOST="${SERVER_HOST:-0.0.0.0}"
PORT="${SERVER_PORT:-9000}"

if [ "${SKIP_OLLAMA_PREFLIGHT:-0}" != "1" ]; then
  if ! curl -fsS "$OLLAMA_URL/api/tags" >/tmp/nlpinference_ollama_tags.json 2>/dev/null; then
    cat <<EOF
Ollama is not reachable at ${OLLAMA_URL}.
Start Ollama first:  scripts/serve_ollama.sh
Set SKIP_OLLAMA_PREFLIGHT=1 to bypass this check.
EOF
    exit 1
  fi
  if ! grep -q "\"name\":\"${MODEL}\"" /tmp/nlpinference_ollama_tags.json; then
    cat <<EOF
Model '${MODEL}' is not installed on ${OLLAMA_URL}.
Pull the model first:  scripts/pull_model.sh
Set SKIP_OLLAMA_PREFLIGHT=1 to bypass this check.
EOF
    exit 1
  fi
fi

exec nice -n 10 conda run -n LangC --no-capture-output \
  uvicorn server:app --host "$HOST" --port "$PORT" --workers 1
