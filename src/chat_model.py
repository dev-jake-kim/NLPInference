"""chat_model.py — Task 2 배치 추론.

data/test_chat.json → outputs/chat_output.json
캐시: model/chat_cache.json (question → answer)
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

_ROOT = Path(__file__).parent.parent
DATA_DIR = _ROOT / "data"
MODEL_DIR = _ROOT / "model"
OUTPUTS_DIR = _ROOT / "outputs"
OUTPUTS_DIR.mkdir(exist_ok=True)
MODEL_DIR.mkdir(exist_ok=True)

CACHE_PATH = MODEL_DIR / "chat_cache.json"


def _load_cache() -> dict[str, str]:
    if CACHE_PATH.exists():
        with open(CACHE_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {}


def _save_cache(cache: dict[str, str]) -> None:
    with open(CACHE_PATH, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)


def _cache_key(question: str) -> str:
    return hashlib.md5(question.encode()).hexdigest()


def run_chat() -> None:
    input_path = DATA_DIR / "test_chat.json"
    output_path = OUTPUTS_DIR / "chat_output.json"

    if not input_path.exists():
        print(f"[SKIP] {input_path} 없음")
        return

    with open(input_path, encoding="utf-8") as f:
        items = json.load(f)

    if not items:
        print(f"[SKIP] {input_path} 비어있음 → 빈 결과 저장")
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump([], f, ensure_ascii=False, indent=2)
        return

    cache = _load_cache()
    miss_count = sum(1 for item in items if _cache_key(item.get("user", "")) not in cache)
    print(f"캐시: {len(items) - miss_count}개 히트, {miss_count}개 추론 필요")

    if miss_count > 0:
        from chain import run_chain_simple, warmup_llm
        warmup_llm()

    results = []
    for item in items:
        question = item.get("user", "")
        key = _cache_key(question)
        if key in cache:
            answer = cache[key]
        else:
            print(f"  Q: {question[:60]}")
            try:
                r = run_chain_simple(question)
                answer = r["answer"]
            except Exception as exc:
                answer = f"[오류] {exc}"
            print(f"  A: {answer[:80]}")
            cache[key] = answer
            _save_cache(cache)
        results.append({"user": question, "model": answer})

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\n저장 완료: {output_path} ({len(results)}개)")


if __name__ == "__main__":
    run_chat()
