"""realtime_model.py — 실시간 정보 반영 추론.

data/test_realtime.json → outputs/realtime_output.json
"""
from __future__ import annotations

import json
from pathlib import Path

_ROOT = Path(__file__).parent.parent  # 프로젝트 루트
DATA_DIR = _ROOT / "data"
OUTPUTS_DIR = _ROOT / "outputs"
OUTPUTS_DIR.mkdir(exist_ok=True)


def run_realtime() -> None:
    input_path = DATA_DIR / "test_realtime.json"
    output_path = OUTPUTS_DIR / "realtime_output.json"

    if not input_path.exists():
        print(f"[SKIP] {input_path} 없음")
        return

    with open(input_path, encoding="utf-8") as f:
        items = json.load(f)

    from chain import run_chain, warmup_llm
    from tqdm import tqdm

    warmup_llm()

    results = []
    for item in tqdm(items, desc="실시간 추론"):
        question = item.get("user", "")
        print(f"  Q: {question[:60]}")
        try:
            r = run_chain(question, use_rag=False)
            answer = r["answer"]
        except Exception as exc:
            answer = f"[오류] {exc}"
        print(f"  A: {answer[:80]}")
        results.append({"user": question, "model": answer})

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\n저장 완료: {output_path}")


if __name__ == "__main__":
    run_realtime()
