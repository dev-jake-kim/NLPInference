#!/usr/bin/env bash
# chatbot.sh — 충봇 실행 (realtime 추론 + UI)
set -euo pipefail
cd "$(dirname "$0")"

if [ -f .env ]; then
  set -a; source .env; set +a
fi

CONDA_ENV="${CONDA_ENV:-LangC}"

echo "[1/2] 실시간 정보 추론 (data/test_realtime.json → outputs/realtime_output.json)"
conda run -n "$CONDA_ENV" --no-capture-output python src/realtime_model.py

echo "[2/2] UI 실행 (http://0.0.0.0:7860)"
conda run -n "$CONDA_ENV" --no-capture-output python chatbot_ui.py
