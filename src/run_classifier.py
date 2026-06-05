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


def _resolve_llm_name(llm_model: str | None = None) -> str:
    """Ollama를 로드하지 않고 사용할 모델명만 반환."""
    available = _ollama_list_models()
    candidates = [llm_model] if llm_model else [LLM_MODEL_PRIMARY, LLM_MODEL_FALLBACK]
    for c in candidates:
        if any(c in m for m in available):
            return next(m for m in available if c in m)
    return llm_model or LLM_MODEL_PRIMARY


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
                r = requests.post(f"{OLLAMA_URL}/api/generate",
                                  json={"model": matched, "prompt": "안녕", "stream": False},
                                  timeout=300)
                if r.ok:
                    print(f"[Step 3] LLM 워밍업 완료: {matched}")
                else:
                    print(f"[Step 3] LLM 워밍업 응답 이상 (status={r.status_code}), 계속 진행")
            except Exception as e:
                print(f"[Step 3] LLM 워밍업 실패: {e}, 계속 진행")
            return matched

    raise RuntimeError(f"사용 가능한 LLM 없음. 설치된 모델: {available}")


# ═══════════════════════════════════════════════════════════════════════════════
# Step 4: LLM few-shot CoT 분류
# ═══════════════════════════════════════════════════════════════════════════════

_FEWSHOT_EXAMPLES: list[dict] | None = None


_LABEL_TO_NAME = LABELS                          # {0: "졸업요건", ...}
_NAME_TO_LABEL = {v: k for k, v in LABELS.items()}  # {"졸업요건": 0, ...}


def _build_fewshot_prompt(question: str, examples: list[dict],
                           use_text_label: bool = False) -> str:
    label_desc = "\n".join(f"  {k}: {v}" for k, v in LABELS.items())
    def _reason(ex_label: int) -> str:
        name = LABELS[ex_label]
        return ", ".join(f"{v}({v == name})" for v in LABELS.values())

    if use_text_label:
        shots = "\n".join(
            f'Q: {ex["question"]}\n'
            f'이유: {_reason(ex["label"])}\n'
            f'Output: {{"label": "{LABELS[ex["label"]]}"}}'
            for ex in examples
        )
        fmt = '{"label": "<카테고리명>"} — 카테고리명은 위 5개 중 하나'
    else:
        shots = "\n".join(
            f'Q: {ex["question"]}\n'
            f'이유: {_reason(ex["label"])}\n'
            f'Output: {{"label": {ex["label"]}}}'
            for ex in examples
        )
        fmt = '{"label": <0-4>}'

    return f"""/no_think
다음 질문을 아래 5개 카테고리 중 하나로 분류하라.

카테고리:
{label_desc}

예시:
{shots}

규칙:
- 각 카테고리가 아닌 이유를 한 줄로 쓴 후 반드시 마지막 줄에 JSON만 출력하라.
- 출력 형식: {fmt}
- JSON 외 다른 텍스트를 마지막 줄에 추가하지 마라.

Q: {question}
이유:"""


def _parse_llm_label(text: str, use_text_label: bool = False) -> int | None:
    """LLM 응답에서 label 추출. 실패 시 None."""
    if use_text_label:
        # JSON 텍스트 레이블 패턴: {"label": "졸업요건"}
        m = re.search(r'"label"\s*:\s*"([^"]+)"', text)
        if m:
            name = m.group(1).strip()
            if name in _NAME_TO_LABEL:
                return _NAME_TO_LABEL[name]
        # fallback: 응답 내 카테고리명 등장 순서 (마지막 매칭)
        found = [(text.rfind(name), idx) for idx, name in LABELS.items() if name in text]
        if found:
            return max(found)[1]
        return None
    else:
        # JSON 숫자 패턴: {"label": 3}
        m = re.search(r'"label"\s*:\s*([0-4])', text)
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
    use_text_label: bool = False,
) -> np.ndarray:
    """LLM few-shot CoT 분류. 캐시 활용.
    use_text_label=True: {"label": "식단안내"} 형식으로 출력 요청
    use_text_label=False: {"label": 3} 숫자 형식 (기본값)
    """
    # num 모드는 기존 캐시와 호환되는 키 사용, text 모드만 새 키
    cache = _load_llm_cache()
    probs = np.ones((len(questions), N_CLASSES)) / N_CLASSES  # uniform default
    parse_fail = 0

    mode_tag = "text" if use_text_label else "num"
    print(f"[Step 4] LLM 분류 시작 ({llm_model}, {len(questions)}개, mode={mode_tag})")
    from tqdm import tqdm
    for i, q in tqdm(enumerate(questions), total=len(questions), desc="LLM 분류"):
        if use_text_label:
            key = hashlib.md5(f"{llm_model}:text:{q}".encode()).hexdigest()
        else:
            key = hashlib.md5(f"{llm_model}:{q}".encode()).hexdigest()  # 기존 캐시 호환
        if key in cache:
            label = cache[key]
        else:
            prompt = _build_fewshot_prompt(q, fewshot_examples, use_text_label)
            try:
                r = requests.post(
                    f"{OLLAMA_URL}/api/generate",
                    json={
                        "model": llm_model,
                        "prompt": prompt,
                        "stream": False,
                        "options": {"temperature": 0, "seed": 42},
                    },
                    timeout=300,
                )
                text = r.json().get("response", "")
                label = _parse_llm_label(text, use_text_label)
                if label is None:
                    parse_fail += 1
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
    fail_rate = parse_fail / len(questions) * 100 if questions else 0
    print(f"[Step 4] LLM 완료 — 파싱 실패: {parse_fail}/{len(questions)} ({fail_rate:.1f}%)")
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
# LLM 결과 CSV 캐시 (재학습 없이 LLM 재사용)
# 경로: model/{model_tag}_{split}_result.csv
# ═══════════════════════════════════════════════════════════════════════════════

def _model_tag(model: str) -> str:
    return re.sub(r"[:/\s.]", "_", model).strip("_")


def _csv_path(model: str, split: str) -> Path:
    return MODEL_DIR / f"{_model_tag(model)}_{split}_result.csv"


def save_llm_csv(model: str, split: str, questions: list[str], probs: np.ndarray) -> None:
    """LLM 확률 결과를 CSV로 저장."""
    import csv
    path = _csv_path(model, split)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["question"] + [f"p{i}" for i in range(N_CLASSES)])
        for q, p in zip(questions, probs):
            writer.writerow([q] + [f"{v:.6f}" for v in p])
    print(f"[LLM CSV 캐시 저장] {path} ({len(questions)}개)")


def load_llm_csv(model: str, split: str) -> tuple[list[str], np.ndarray] | None:
    """CSV 캐시 로드. 없으면 None 반환."""
    import csv
    path = _csv_path(model, split)
    if not path.exists():
        return None
    questions, probs = [], []
    with open(path, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            questions.append(row["question"])
            probs.append([float(row[f"p{i}"]) for i in range(N_CLASSES)])
    print(f"[LLM CSV 캐시 로드] {path} ({len(questions)}개)")
    return questions, np.array(probs)


def _align_probs(cached_qs: list[str], cached_probs: np.ndarray,
                  questions: list[str]) -> np.ndarray:
    """캐시된 결과를 현재 questions 순서에 맞게 정렬."""
    q_map = {q: p for q, p in zip(cached_qs, cached_probs)}
    uniform = np.ones(N_CLASSES) / N_CLASSES
    return np.array([q_map.get(q, uniform) for q in questions])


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
    split_name: str | None = None,
) -> list[dict]:
    """전체 추론 파이프라인 실행. classifier.ipynb에서 호출.
    split_name: CSV 캐시 식별자 (e.g. 'valid', 'test', 'test_cls'). None이면 입력 파일명 사용.
    """
    input_path = input_path or (DATA_DIR / "test_cls.json")
    split_name = split_name or input_path.stem

    with open(input_path, encoding="utf-8") as f:
        items = json.load(f)
    questions = [it["question"] for it in items]

    if not questions:
        print("[경고] 입력 데이터가 비어있습니다.")
        return []

    print(f"=== 분류기 추론 시작 ({len(questions)}개, CUDA {cuda_n}, split={split_name}) ===")

    # Step 1: Encoder
    p_encoder = predict_encoder(questions, cuda_n=cuda_n)

    # Step 2: TF-IDF
    p_tfidf = predict_tfidf(questions)

    # Step 3-5: LLM (CSV 캐시 있으면 건너뜀)
    llm_name = _resolve_llm_name(llm_model)
    csv_data = load_llm_csv(llm_name, split_name)
    if csv_data is not None:
        print(f"[Step 3-5] LLM 캐시 사용 → Ollama 호출 건너뜀")
        p_llm = _align_probs(csv_data[0], csv_data[1], questions)
    else:
        active_llm = load_llm(llm_model)
        examples = fewshot_examples or _load_default_fewshot()
        p_llm = predict_llm(questions, active_llm, examples)
        save_llm_csv(active_llm, split_name, questions, p_llm)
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
