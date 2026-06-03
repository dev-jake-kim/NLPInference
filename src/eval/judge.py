"""EXAONE-4.5-33B LLM-as-judge 클라이언트.

채점 차원 (각 1~5점):
  coherence    — 답변이 질문 맥락에서 논리적으로 말이 되는지
  completeness — 모든 하위 요구를 빠짐없이 충족했는지
  fulfillment  — 학생의 궁금증/요구가 실제로 해소되었는지 ("모른다"는 미해소)
  helpfulness  — 명확·간결·실사용 가능한지

empty_answer(빈 답변)는 judge에 보내지 않고 전 차원 1점으로 처리.
judge 호출/파싱 실패 시 is_error=True, 분석에서 별도 표기.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field

import requests

JUDGE_BASE_URL = "http://168.188.125.29:8000/v1"
JUDGE_MODEL = "LGAI-EXAONE/EXAONE-4.5-33B"
_EVIDENCE_PER_TOOL_CHARS = 200
_TOTAL_EVIDENCE_CHARS = 600

logger = logging.getLogger(__name__)

# 짧은 프롬프트: reasoning 토큰을 최소화
_SYSTEM = "한국어 챗봇 평가자. JSON만 출력."

_USER_TMPL = """\
질문: {question}
답변: {answer}
근거: {evidence}{answerable_note}
accuracy/completeness/grounding/helpfulness 각 1-5점. JSON만:
{{"accuracy":X,"completeness":X,"grounding":X,"helpfulness":X,"overall":X,"reason":"한국어 이유"}}"""


@dataclass
class JudgeResult:
    accuracy: int = 0
    completeness: int = 0
    grounding: int = 0
    helpfulness: int = 0
    overall: int = 0
    reason: str = ""
    is_error: bool = False
    is_empty: bool = False
    error_msg: str = ""

    def scores(self) -> dict[str, int]:
        return {
            "accuracy": self.accuracy,
            "completeness": self.completeness,
            "grounding": self.grounding,
            "helpfulness": self.helpfulness,
            "overall": self.overall,
        }


def _build_evidence(tool_calls: list[dict]) -> str:
    if not tool_calls:
        return "(도구 미사용)"
    parts = []
    for tc in tool_calls:
        name = tc.get("tool_name", "")
        result = tc.get("result_text", "")[:_EVIDENCE_PER_TOOL_CHARS]
        parts.append(f"[{name}]\n{result}")
    return "\n\n".join(parts)[:_TOTAL_EVIDENCE_CHARS]


def _parse(text: str) -> dict | None:
    """content 또는 reasoning 텍스트에서 채점 JSON을 추출한다.
    전략: (1) 직접 JSON 파싱 → (2) 중괄호 블록 추출 → (3) 개별 필드 regex 추출
    reasoning 필드에서 쓰일 때는 마지막(최종) 값을 사용한다.
    """
    # 1) 직접 파싱
    try:
        d = json.loads(text)
        if isinstance(d, dict) and "accuracy" in d:
            return d
    except json.JSONDecodeError:
        pass

    # 2) 중괄호 블록 추출 — 여러 개면 마지막 완전한 블록 사용
    candidates = re.findall(r"\{[^{}]+\}", text, re.DOTALL)
    for block in reversed(candidates):  # 마지막(최종) 블록 우선
        try:
            d = json.loads(block)
            if isinstance(d, dict) and "accuracy" in d:
                return d
        except json.JSONDecodeError:
            pass

    # 3) 개별 필드 regex 추출 (reasoning 전체에서 마지막 언급값 사용)
    scores: dict = {}
    for field in ("accuracy", "completeness", "grounding", "helpfulness", "overall"):
        matches = re.findall(rf'"{field}"[^:]*:\s*([1-5])', text)
        if matches:
            scores[field] = int(matches[-1])  # 최종값

    # reason 필드 추출
    m = re.search(r'"reason"[^:]*:\s*"([^"]{5,})"', text)
    if m:
        scores["reason"] = m.group(1)

    if len(scores) >= 4:
        if "overall" not in scores and scores:
            vals = [scores[k] for k in ("accuracy", "completeness", "grounding", "helpfulness") if k in scores]
            scores["overall"] = round(sum(vals) / len(vals)) if vals else 0
        return scores

    return None


def score(
    question: str,
    answer: str,
    tool_calls: list[dict],
    answerable: bool = True,
) -> JudgeResult:
    """답변을 EXAONE judge로 채점한다. 빈 답변은 judge 호출 없이 전 차원 1점 반환."""
    if not answer.strip():
        logger.warning("judge | empty_answer for question=%r", question[:60])
        return JudgeResult(
            accuracy=1, completeness=1, grounding=1, helpfulness=1, overall=1,
            reason="빈 답변 (에이전트 버그 — _strip_thinking 과다 제거 추정)",
            is_empty=True,
        )

    note = (
        "\n[참고: answerable=false — 현재 데이터로 답하기 어려운 질문. "
        "'확인 불가'라는 정직한 답변은 grounding 5점.]\n"
        if not answerable else ""
    )
    user_content = _USER_TMPL.format(
        question=question,
        answer=answer,
        evidence=_build_evidence(tool_calls),
        answerable_note=note,
    )
    payload = {
        "model": JUDGE_MODEL,
        "messages": [
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": user_content},
        ],
        "temperature": 0,
        "max_tokens": 2000,
    }

    for attempt in range(2):
        try:
            resp = requests.post(
                f"{JUDGE_BASE_URL}/chat/completions",
                json=payload,
                timeout=200,
            )
            resp.raise_for_status()
            msg = resp.json()["choices"][0]["message"]
            # EXAONE-4.5-33B reasoning 모드: content=null, 답변이 reasoning 필드에 포함
            content = msg.get("content") or msg.get("reasoning") or ""
            data = _parse(content)
            if data and all(k in data for k in ("accuracy", "completeness", "grounding", "helpfulness")):
                acc = int(data["accuracy"])
                com = int(data["completeness"])
                grd = int(data["grounding"])
                hlp = int(data["helpfulness"])
                ovr = int(data.get("overall", round((acc + com + grd + hlp) / 4)))
                logger.debug(
                    "judge | OK  a=%d c=%d g=%d h=%d  q=%r",
                    acc, com, grd, hlp, question[:40],
                )
                return JudgeResult(
                    accuracy=acc, completeness=com, grounding=grd,
                    helpfulness=hlp, overall=ovr,
                    reason=data.get("reason", ""),
                )
            logger.warning("judge | parse fail attempt=%d  content=%r", attempt, content[:200])
        except Exception as exc:
            logger.warning("judge | request fail attempt=%d: %s", attempt, exc)

    return JudgeResult(is_error=True, error_msg="judge 호출/파싱 2회 실패")
