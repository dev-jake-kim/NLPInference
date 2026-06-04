"""Claude Code가 직접 결과를 분석하는 방식으로 운영.
judge.py는 run_eval.py 호환을 위한 stub만 제공.
"""
from __future__ import annotations
from dataclasses import dataclass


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
    error_msg: str = ""


def score(
    question: str,
    answer: str,
    tool_calls: list[dict],
    answerable: bool = True,
    **kwargs,
) -> JudgeResult:
    """자동 채점 없음 — Claude Code가 직접 결과 JSON을 보고 분석."""
    if not answer.strip():
        return JudgeResult(is_empty=True, reason="빈 답변")
    return JudgeResult(overall=0, reason="(Claude 직접 분석)")
