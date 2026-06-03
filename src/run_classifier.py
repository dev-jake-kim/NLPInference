"""run_classifier.py — 질문 유형 분류기 추론 모듈

7단계 파이프라인:
  1. Encoder load (CUDA N) → predict_proba → unload
  2. TF-IDF predict (CPU)
  3. Ollama에 LLM 로드
  4. LLM few-shot CoT 분류
  5. LLM 언로드
  6. 앙상블 가중치 적용
  7. cls_output.json 저장

직접 실행:
  python run_classifier.py --cuda 1
  python run_classifier.py --cuda 0 --llm qwen3:14b

노트북 import:
  from run_classifier import run_all
  run_all(cuda_n=1)
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import requests

# ── 경로 설정 ─────────────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR   = ROOT / "data"
MODEL_DIR  = ROOT / "model"
OUTPUT_DIR = ROOT / "outputs"

OUTPUT_DIR.mkdir(exist_ok=True)
MODEL_DIR.mkdir(exist_ok=True)

# ── 설정 ──────────────────────────────────────────────────────────────────────
LABELS = {0: "졸업요건", 1: "학교공지", 2: "학사일정", 3: "식단안내", 4: "통학/셔틀버스"}
N_CLASSES = 5

LLM_MODEL_PRIMARY  = "qwen3:14b"
LLM_MODEL_FALLBACK = "solar-pro"
OLLAMA_URL = "http://127.0.0.1:11434"

ENCODER_MODEL_NAME = "klue/roberta-base"
ENCODER_SAVE_PATH  = MODEL_DIR / "encoder_model"
TFIDF_SAVE_PATH    = MODEL_DIR / "tfidf_model.pkl"
WEIGHTS_SAVE_PATH  = MODEL_DIR / "ensemble_weights.json"
LLM_CACHE_PATH     = MODEL_DIR / "llm_cache.json"


# ═══════════════════════════════════════════════════════════════════════════════
# Step 1: Encoder 추론
# ═══════════════════════════════════════════════════════════════════════════════

def predict_encoder(questions: list[str], cuda_n: int = 1) -> np.ndarray:
    """Encoder 로드 → softmax 확률 반환 → GPU 메모리 해제"""
    import torch
    from transformers import AutoTokenizer, AutoModelForSequenceClassification

    device = torch.device(f"cuda:{cuda_n}" if torch.cuda.is_available() else "cpu")
    print(f"[Step 1] Encoder 로드 중 ({ENCODER_SAVE_PATH}, device={device})")

    tokenizer = AutoTokenizer.from_pretrained(str(ENCODER_SAVE_PATH))
    model = AutoModelForSequenceClassification.from_pretrained(
        str(ENCODER_SAVE_PATH),
        torch_dtype=torch.bfloat16 if device.type == "cuda" else torch.float32,
    ).to(device).eval()

    all_probs: list[np.ndarray] = []
    batch_size = 64
    with torch.no_grad():
        for i in range(0, len(questions), batch_size):
            batch = questions[i : i + batch_size]
            enc = tokenizer(batch, padding=True, truncation=True,
                            max_length=64, return_tensors="pt").to(device)
            logits = model(**enc).logits
            probs = torch.softmax(logits, dim=-1).cpu().float().numpy()
            all_probs.append(probs)

    result = np.concatenate(all_probs, axis=0)

    del model, tokenizer
    gc.collect()
    if device.type == "cuda":
        torch.cuda.empty_cache()
    print(f"[Step 1] Encoder 완료 — GPU 메모리 해제")
    return result


# ═══════════════════════════════════════════════════════════════════════════════
# Step 2: TF-IDF 추론
# ═══════════════════════════════════════════════════════════════════════════════

def predict_tfidf(questions: list[str]) -> np.ndarray:
    """저장된 TF-IDF + LogisticRegression 모델로 확률 반환"""
    import joblib
    print(f"[Step 2] TF-IDF 추론 중 ({TFIDF_SAVE_PATH})")
    pipeline = joblib.load(str(TFIDF_SAVE_PATH))
    probs = pipeline.predict_proba(questions)
    print(f"[Step 2] TF-IDF 완료")
    return probs


# ═══════════════════════════════════════════════════════════════════════════════
# Step 3: Ollama LLM 로드
# ═══════════════════════════════════════════════════════════════════════════════

def _ollama_list_models() -> list[str]:
    try:
        r = requests.get(f"{OLLAMA_URL}/api/tags", timeout=5)
        return [m["name"] for m in r.json().get("models", [])]
    except Exception:
        return []


def load_llm(llm_model: str | None = None) -> str:
    """사용할 LLM 모델명 반환. 없으면 fallback."""
    available = _ollama_list_models()
    candidates = [llm_model] if llm_model else [LLM_MODEL_PRIMARY, LLM_MODEL_FALLBACK]

    for candidate in candidates:
        if any(candidate in m for m in available):
            matched = next(m for m in available if candidate in m)
            print(f"[Step 3] LLM 모델 선택: {matched}")
            # warm-up (로드 트리거)
            try:
                requests.post(f"{OLLAMA_URL}/api/generate",
                              json={"model": matched, "prompt": "안녕", "stream": False},
                              timeout=60)
            except Exception:
                pass
            return matched

    raise RuntimeError(f"사용 가능한 LLM 없음. 설치된 모델: {available}")


# ═══════════════════════════════════════════════════════════════════════════════
# Step 4: LLM few-shot CoT 분류
# ═══════════════════════════════════════════════════════════════════════════════

_FEWSHOT_EXAMPLES: list[dict] | None = None


def _build_fewshot_prompt(question: str, examples: list[dict]) -> str:
    label_desc = "\n".join(f"  {k}: {v}" for k, v in LABELS.items())
    shots = "\n".join(
        f'Q: {ex["question"]}\n'
        f'이유: 졸업요건({0 == ex["label"]}), 학교공지({1 == ex["label"]}), 학사일정({2 == ex["label"]}), 식단안내({3 == ex["label"]}), 통학/셔틀버스({4 == ex["label"]})\n'
        f'Output: {{"label": {ex["label"]}}}'
        for ex in examples
    )
    return f"""/no_think
다음 질문을 아래 5개 카테고리 중 하나로 분류하라.

카테고리:
{label_desc}

예시:
{shots}

규칙:
- 각 카테고리가 아닌 이유를 한 줄로 쓴 후 반드시 마지막 줄에 JSON만 출력하라.
- 출력 형식: {{"label": <0-4>}}
- JSON 외 다른 텍스트를 마지막 줄에 추가하지 마라.

Q: {question}
이유:"""


def _parse_llm_label(text: str) -> int | None:
    """LLM 응답에서 label 추출. 실패 시 None."""
    # JSON 패턴
    m = re.search(r'\{[^}]*"label"\s*:\s*(\d)[^}]*\}', text)
    if m:
        return int(m.group(1))
    # 마지막 숫자 fallback
    nums = re.findall(r'\b([0-4])\b', text)
    return int(nums[-1]) if nums else None


def _load_llm_cache() -> dict[str, int]:
    if LLM_CACHE_PATH.exists():
        with open(LLM_CACHE_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {}


def _save_llm_cache(cache: dict[str, int]) -> None:
    with open(LLM_CACHE_PATH, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)


def predict_llm(
    questions: list[str],
    llm_model: str,
    fewshot_examples: list[dict],
    verbose: bool = True,
) -> np.ndarray:
    """LLM few-shot CoT 분류. 캐시 활용."""
    cache = _load_llm_cache()
    probs = np.ones((len(questions), N_CLASSES)) / N_CLASSES  # uniform default

    print(f"[Step 4] LLM 분류 시작 ({llm_model}, {len(questions)}개)")
    for i, q in enumerate(questions):
        key = hashlib.md5(f"{llm_model}:{q}".encode()).hexdigest()
        if key in cache:
            label = cache[key]
        else:
            prompt = _build_fewshot_prompt(q, fewshot_examples)
            try:
                r = requests.post(
                    f"{OLLAMA_URL}/api/generate",
                    json={
                        "model": llm_model,
                        "prompt": prompt,
                        "stream": False,
                        "options": {"temperature": 0, "seed": 42},
                    },
                    timeout=120,
                )
                text = r.json().get("response", "")
                label = _parse_llm_label(text)
                if label is None:
                    if verbose:
                        print(f"  [경고] 파싱 실패 (q={q[:30]}) → uniform 사용")
                    label = -1
            except Exception as exc:
                if verbose:
                    print(f"  [오류] {exc}")
                label = -1

            if label >= 0:
                cache[key] = label

        if label >= 0:
            p = np.zeros(N_CLASSES)
            p[label] = 1.0
            probs[i] = p

        if verbose and (i + 1) % 50 == 0:
            print(f"  진행: {i+1}/{len(questions)}")

    _save_llm_cache(cache)
    print(f"[Step 4] LLM 완료 (캐시 저장: {LLM_CACHE_PATH})")
    return probs


# ═══════════════════════════════════════════════════════════════════════════════
# Step 5: LLM 언로드
# ═══════════════════════════════════════════════════════════════════════════════

def unload_llm(llm_model: str) -> None:
    print(f"[Step 5] LLM 언로드: {llm_model}")
    try:
        requests.post(
            f"{OLLAMA_URL}/api/generate",
            json={"model": llm_model, "prompt": "", "keep_alive": 0},
            timeout=10,
        )
    except Exception:
        pass


# ═══════════════════════════════════════════════════════════════════════════════
# Step 6 & 7: 앙상블 + cls_output.json 저장
# ═══════════════════════════════════════════════════════════════════════════════

def load_weights() -> tuple[float, float, float]:
    if WEIGHTS_SAVE_PATH.exists():
        w = json.loads(WEIGHTS_SAVE_PATH.read_text())
        return w["tfidf"], w["encoder"], w["llm"]
    return 1 / 3, 1 / 3, 1 / 3


def ensemble_predict(
    p_tfidf: np.ndarray,
    p_encoder: np.ndarray,
    p_llm: np.ndarray,
    weights: tuple[float, float, float] | None = None,
) -> np.ndarray:
    if weights is None:
        weights = load_weights()
    w_t, w_e, w_l = weights
    combined = w_t * p_tfidf + w_e * p_encoder + w_l * p_llm
    return combined.argmax(axis=1)


def save_cls_output(questions: list[str], labels: np.ndarray) -> None:
    out = [{"question": q, "label": int(l)} for q, l in zip(questions, labels)]
    path = OUTPUT_DIR / "cls_output.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"[Step 7] 저장 완료: {path} ({len(out)}개)")


# ═══════════════════════════════════════════════════════════════════════════════
# 메인 파이프라인
# ═══════════════════════════════════════════════════════════════════════════════

def run_all(
    cuda_n: int = 1,
    llm_model: str | None = None,
    input_path: Path | None = None,
    fewshot_examples: list[dict] | None = None,
) -> list[dict]:
    """전체 추론 파이프라인 실행. classifier.ipynb에서 호출."""
    input_path = input_path or (DATA_DIR / "test_cls.json")

    # 입력 로드
    with open(input_path, encoding="utf-8") as f:
        items = json.load(f)
    questions = [it["question"] for it in items]

    if not questions:
        print("[경고] 입력 데이터가 비어있습니다.")
        return []

    print(f"=== 분류기 추론 시작 ({len(questions)}개, CUDA {cuda_n}) ===")

    # Step 1: Encoder
    p_encoder = predict_encoder(questions, cuda_n=cuda_n)

    # Step 2: TF-IDF
    p_tfidf = predict_tfidf(questions)

    # Step 3-5: LLM
    active_llm = load_llm(llm_model)
    examples = fewshot_examples or _load_default_fewshot()
    p_llm = predict_llm(questions, active_llm, examples)
    unload_llm(active_llm)

    # Step 6-7: 앙상블 & 저장
    labels = ensemble_predict(p_tfidf, p_encoder, p_llm)
    save_cls_output(questions, labels)

    results = [{"question": q, "label": int(l)} for q, l in zip(questions, labels)]
    print("=== 추론 완료 ===")
    return results


def _load_default_fewshot() -> list[dict]:
    """train.json에서 클래스당 2개 샘플링."""
    train_path = DATA_DIR / "train.json"
    if not train_path.exists():
        return []
    with open(train_path, encoding="utf-8") as f:
        data = json.load(f)
    examples: list[dict] = []
    for label in range(N_CLASSES):
        subset = [d for d in data if d["label"] == label][:2]
        examples.extend(subset)
    return examples


# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent))

    parser = argparse.ArgumentParser(description="질문 분류기 추론")
    parser.add_argument("--cuda", type=int, default=1, help="Encoder GPU 번호 (default: 1)")
    parser.add_argument("--llm", type=str, default=None,
                        help=f"LLM 모델명 (default: {LLM_MODEL_PRIMARY})")
    parser.add_argument("--input", type=str, default=None,
                        help="입력 JSON 파일 경로 (default: data/test_cls.json)")
    args = parser.parse_args()

    run_all(
        cuda_n=args.cuda,
        llm_model=args.llm,
        input_path=Path(args.input) if args.input else None,
    )
