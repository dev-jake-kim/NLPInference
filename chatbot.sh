#!/usr/bin/env bash
# chatbot.sh — 챗봇 배치 추론 + UI 실행
set -euo pipefail
cd "$(dirname "$0")"

if [ -f .env ]; then
  set -a; source .env; set +a
fi

CONDA_ENV="${CONDA_ENV:-LangC}"

echo "[1/3] 챗봇 배치 추론 (data/test_chat.json → outputs/chat_output.json)"
conda run -n "$CONDA_ENV" --no-capture-output python chatbot_ui.py --batch

echo "[2/3] 실시간 정보 추론 (data/test_realtime.json → outputs/realtime_output.json)"
conda run -n "$CONDA_ENV" --no-capture-output python realtime_model.py

echo "[3/3] UI 실행"
conda run -n "$CONDA_ENV" --no-capture-output python chatbot_ui.py --ui
