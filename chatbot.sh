#!/usr/bin/env bash
# chatbot.sh — 충봇 실행 (Task 2 배치 + Task 3 실시간 + UI)
set -euo pipefail
cd "$(dirname "$0")"

if [ -f .env ]; then
  set -a; source .env; set +a
fi
echo "classifier.ipynb를 실행하지 않았다면 실행후 이 스크립트를 실행하길 바랍니다."
echo "실행시 연산이 무겁습니다. 캐싱되므로 실행중 종료된다면 그냥 다시 실행하면 됩니다."
echo "[1/3] 챗봇 배치 추론 (data/test_chat.json → outputs/chat_output.json)"
python src/chat_model.py

echo "[2/3] 실시간 정보 추론 (data/test_realtime.json → outputs/realtime_output.json)"
python src/realtime_model.py

echo "[3/3] UI 실행"
python scripts/run_colab_server.py
