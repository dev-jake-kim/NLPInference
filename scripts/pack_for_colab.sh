#!/usr/bin/env bash
# Google Colab 배포용 zip 생성
# 사용법: bash scripts/pack_for_colab.sh [출력경로]
# 기본 출력: ~/nlp_project.zip
set -euo pipefail
cd "$(dirname "$0")/.."

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
OUTPUT="${1:-$PROJECT_DIR/nlp.zip}"

echo "📦 충봇 Colab 패키지 생성 중..."
echo "   출력: $OUTPUT"
echo ""

rm -f "$OUTPUT"
zip -r "$OUTPUT" . \
  -x "*.pyc" \
  -x "*/__pycache__/*" \
  -x "logs/*" \
  -x "src/docs/*" \
  -x ".omc/*" \
  -x ".git/*" \
  -x "model/encoder_model/checkpoint-*" \
  -x "model/llm_cache.json" \
  -x "model/chat_cache.json" \
  -x "*cache*.json" \
  -x "outputs/*" \
  -x "nlp.zip"

SIZE=$(du -sh "$OUTPUT" | cut -f1)
echo ""
echo "✅ 완료: $OUTPUT ($SIZE)"
echo ""
echo "다음 단계:"
echo "  1. $OUTPUT 을 Google Drive에 업로드"
echo "  2. Colab에서 scripts/colab_setup.ipynb 실행"
