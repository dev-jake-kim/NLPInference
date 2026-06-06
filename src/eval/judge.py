"""Claude Code가 직접 결과를 분석하는 방식으로 운영.
judge.py는 헤징(자신감 부족) 감지 + run_eval.py 호환 stub 제공.
"""
from __future__ import annotations
from dataclasses import dataclass, field

# 답변에서 자신감 부족을 나타내는 표현 목록
# answerable=True 쿼리에서 이런 표현이 나오면 ⚠️ 처리
_HEDGING_PATTERNS: list[str] = [
    "정확하지 않을 수 있",
    "정확하지 않을 수도",
    "직접 확인이 필요",
    "확실하지 않",
    "불확실",
    "최신 정보가 아닐",
    "정보가 변경될 수 있",
    "내용이 변경될 수 있",
    "최신 정보와 다를 수 있",
    "다를 수 있",
    "오류가 있을 수 있",
    "잘못됐을 수 있",
    "잘못된 정보",
    "참고로만",
    "참고용으로만",
    "정확한 정보를 제공하기 어렵",
    "제가 확인하기 어렵",
    "보장할 수 없",
]


def _check_hedging(answer: str) -> bool:
    return any(p in answer for p in _HEDGING_PATTERNS)


@dataclass
class JudgeResult:
    overall: int = 0
    accuracy: int = 0
    completeness: int = 0
    grounding: int = 0
    helpfulness: int = 0
    reason: str = ""
    is_error: bool = False
    is_empty: bool = False
    is_hedging: bool = False
    error_msg: str = ""


def score(
    question: str,
    answer: str,
    tool_calls: list[dict],
    answerable: bool = True,
    **kwargs,
) -> JudgeResult:
    """헤징 감지만 자동 수행. 나머지는 Claude Code가 직접 결과 JSON을 보고 분석."""
    if not answer.strip():
        return JudgeResult(is_empty=True, reason="빈 답변")

    # answerable=True 쿼리에서만 헤징 페널티 부여
    hedging = answerable and _check_hedging(answer)
    return JudgeResult(
        overall=0,
        is_hedging=hedging,
        reason="(Claude 직접 분석)" if not hedging else f"헤징 감지: {next(p for p in _HEDGING_PATTERNS if p in answer)}",
    )
