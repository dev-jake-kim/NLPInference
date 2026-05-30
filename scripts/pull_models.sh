#!/usr/bin/env bash
set -euo pipefail

MODELS=(
  "solar-pro"
  "exaone3.5:7.8b"
  "qwen3:14b-q6_k"
)

for model in "${MODELS[@]}"; do
  echo "==> pulling $model ..."
  ollama pull "$model"
  size=$(ollama show "$model" 2>/dev/null | grep -i "size\|quantization\|parameters" | head -5 || true)
  echo "  $size"
  echo ""
done

echo "완료. 현재 설치된 모델:"
ollama list
