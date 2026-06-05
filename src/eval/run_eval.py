"""평가 러너: 쿼리셋 실행 + 객관 채점 + judge 채점 결합.

사용법:
  python -m eval.run_eval                    # 기본 쿼리셋 실행
  python -m eval.run_eval --round 1          # 라운드 1 (이전 round-0.json 대비 델타)
  python -m eval.run_eval --seed 42          # 에이전트 시드 고정
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import date
from pathlib import Path

from chain import run_chain
from eval.judge import JudgeResult, score as judge_score
from eval.queries import QUERIES, Query
from eval.report import save_round, update_score_trend

EVAL_DIR = Path("docs/eval")
SEED_DEFAULT = 42  # M1: eval 모드 시 고정 시드


# ── 객관 채점 ──────────────────────────────────────────────────────────────

def _check_tools(query: Query, actual_tools: list[str]) -> tuple[bool, str]:
    expected = query["expected_tools"]
    missing = [t for t in expected if t not in set(actual_tools)]
    if missing:
        return False, f"미호출: {missing}"
    return True, "OK"


def _count_duplicates(tool_calls: list[dict]) -> int:
    seen: set[tuple] = set()
    dups = 0
    for tc in tool_calls:
        key = (tc.get("tool_name", ""), repr(sorted(tc.get("tool_args", {}).items())))
        if key in seen:
            dups += 1
        seen.add(key)
    return dups


# ── 단일 쿼리 평가 ─────────────────────────────────────────────────────────

def eval_one(query: Query, model: str | None = None, seed: int | None = None) -> dict:
    tc_id = query["id"]
    q_text = query["query"]
    print(f"  [{tc_id}] {q_text[:55]}")

    t0 = time.time()
    try:
        result = run_chain(q_text, use_rag=False, model=model, seed=seed)
        elapsed = round(time.time() - t0, 1)
        answer = result.get("answer", "")
        tool_calls = result.get("tool_calls", [])
        error = None
    except Exception as exc:
        elapsed = round(time.time() - t0, 1)
        answer, tool_calls, error = "", [], str(exc)
        print(f"    ❌ ERROR: {exc}")

    tool_names = [tc["tool_name"] for tc in tool_calls]
    tool_ok, tool_note = _check_tools(query, tool_names)
    dups = _count_duplicates(tool_calls)
    is_empty = not answer.strip()
    # judge 채점 (헤징 감지 포함)
    j: JudgeResult = judge_score(
        question=q_text,
        answer=answer,
        tool_calls=tool_calls,
        answerable=query["answerable"],
    )

    # ── 판정 기준 ────────────────────────────────────────────────────
    # ❌: 도구 미호출 | 빈 답변
    # ⚠️: 헤징(자신감 부족) | 중복 호출
    # ✅: 도구 호출 + 헤징 없음 + 중복 없음 + 내용 있음
    if is_empty or not tool_names:
        verdict = "❌"
    elif j.is_hedging or dups > 0:
        verdict = "⚠️"
    else:
        verdict = "✅"

    hedge_tag = " [헤징]" if j.is_hedging else ""
    print(
        f"    {verdict} {elapsed}s | 도구: {tool_names} | "
        f"중복={dups}{hedge_tag}"
    )

    return {
        "id": tc_id,
        "type": query["type"],
        "query": q_text,
        "answerable": query["answerable"],
        "answer": answer,
        "tool_names": tool_names,
        "tool_ok": tool_ok,
        "tool_note": tool_note,
        "duplicates": dups,
        "empty_answer": is_empty,
        "hedging": j.is_hedging,
        "hedging_reason": j.reason if j.is_hedging else "",
        "elapsed": elapsed,
        "error": error,
        "judge": {
            "accuracy": j.accuracy,
            "completeness": j.completeness,
            "grounding": j.grounding,
            "helpfulness": j.helpfulness,
            "overall": j.overall,
            "reason": j.reason,
            "is_error": j.is_error,
            "is_empty": j.is_empty,
            "is_hedging": j.is_hedging,
            "error_msg": j.error_msg,
        },
        "verdict": verdict,
    }


# ── 전체 쿼리셋 실행 ───────────────────────────────────────────────────────

def run_round(
    round_n: int,
    queries: list[Query] | None = None,
    model: str | None = None,
    seed: int = SEED_DEFAULT,
) -> list[dict]:
    queries = queries or QUERIES
    print(f"\n{'='*65}")
    print(f"  Round {round_n}  |  {len(queries)}개 쿼리  |  seed={seed}  |  {date.today()}")
    print(f"{'='*65}")

    results = [eval_one(q, model=model, seed=seed) for q in queries]

    # 요약 출력
    passed = sum(1 for r in results if r["verdict"] == "✅")
    warned = sum(1 for r in results if r["verdict"] == "⚠️")
    failed = sum(1 for r in results if r["verdict"] == "❌")
    total_dups = sum(r["duplicates"] for r in results)
    hedging_count = sum(1 for r in results if r.get("hedging"))
    empty_answers = sum(1 for r in results if r["empty_answer"])

    print(f"\n  결과: ✅{passed}  ⚠️{warned}  ❌{failed}  |  "
          f"헤징={hedging_count}  |  중복={total_dups}  |  빈답변={empty_answers}")
    return results


# ── 메인 ──────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="충봇 평가 러너")
    parser.add_argument("--round", type=int, default=0, help="라운드 번호")
    parser.add_argument("--seed", type=int, default=SEED_DEFAULT, help="에이전트 시드")
    parser.add_argument("--model", type=str, default=None, help="Ollama 모델 태그")
    parser.add_argument("--no-report", action="store_true", help="MD/JSON 저장 건너뜀")
    args = parser.parse_args()

    results = run_round(round_n=args.round, seed=args.seed, model=args.model)

    if not args.no_report:
        prev_path = EVAL_DIR / f"round-{args.round - 1}.json"
        prev_results = None
        if args.round > 0 and prev_path.exists():
            with open(prev_path, encoding="utf-8") as f:
                prev_results = json.load(f).get("results")
        save_round(args.round, results, prev_results)
        update_score_trend(args.round, results)
        print(f"\n  → docs/eval/round-{args.round}.md  /  .json  저장 완료")


if __name__ == "__main__":
    main()
