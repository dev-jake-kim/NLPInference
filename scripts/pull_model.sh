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
export OLLAMA_HOST="${OLLAMA_HOST:-127.0.0.1:11434}"

echo "Pulling model: ${MODEL}"
ollama pull "$MODEL"
