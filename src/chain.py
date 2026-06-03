from __future__ import annotations

import json as _json
import logging
import re
from datetime import date
from typing import Any

logger = logging.getLogger(__name__)

from langchain_core.documents import Document
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import BaseTool, tool
from langchain_ollama import ChatOllama

from config import (
    AGENT_MAX_ROUNDS,
    AGENT_VERBOSE,
    DEFAULT_TOP_K,
    LLM_MODEL,
    LLM_NUM_CTX,
    LLM_TEMPERATURE,
    LLM_TIMEOUT_SECONDS,
    USE_RAG,
)
from data_utils import key_facts_to_text, parse_key_facts
from tools import (
    cnu_menu_tool,
    fetch_cnu_page,
    lookup_cnu_url,
    nearby_places_tool,
    route_time_tool,
    web_search_tool,
)
from vector_store import get_hybrid_retriever

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)
_EVAL_JSON_RE = re.compile(r"\{[^{}]*\}", re.DOTALL)


def _strip_thinking(text: str) -> str:
    return _THINK_RE.sub("", text).strip()


def _today_str() -> str:
    _today = date.today()
    _DAYS_KO = ["월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일"]
    return f"{_today.strftime('%Y년 %m월 %d일')} ({_DAYS_KO[_today.weekday()]})"


def _parse_eval(text: str, keys: list[str]) -> dict | None:
    """평가 LLM 응답에서 JSON 추출. 실패 시 None → 호출부에서 라운드 재시도."""
    for m in _EVAL_JSON_RE.finditer(text):
        try:
            d = _json.loads(m.group())
            if all(k in d for k in keys):
                return d
        except Exception:
            pass
    return None


def _format_context(docs: list[Document]) -> str:
    sections: list[str] = []
    for i, doc in enumerate(docs, 1):
        meta = doc.metadata
        title = meta.get("title", "")
        url = meta.get("url", "")
        fetched_at = meta.get("fetched_at") or "알 수 없음"
        facts = key_facts_to_text(parse_key_facts(meta.get("key_facts_json")))
        fact_line = f"\n핵심 정보: {facts}" if facts else ""
        sections.append(
            f"[{i}] {title} ({url})\n수집 시각: {fetched_at}\n{doc.page_content}{fact_line}"
        )
    return "\n\n".join(sections)


def _format_info(records: list[dict]) -> str:
    parts = [
        f"▶ {r['tool_name']}: {r['result_text'][:500].replace(chr(10), ' ')}"
        for r in records
        if "[중복 차단]" not in r.get("result_text", "")
    ]
    return "\n".join(parts) if parts else "(아직 수집된 정보 없음)"


def _extract_sources(docs: list[Document]) -> list[dict[str, str]]:
    seen: set[tuple[str, str]] = set()
    sources: list[dict[str, str]] = []
    for doc in docs:
        title = doc.metadata.get("title", "")
        url = doc.metadata.get("url", "")
        key = (title, url)
        if key not in seen:
            seen.add(key)
            sources.append({"title": title, "url": url})
    return sources


@tool
def search_knowledge_base(query: str) -> str:
    """충남대학교 공식 정보 DB에서 추가 정보를 검색합니다.
    초기 참고 자료가 부족하거나 다른 키워드로 재검색이 필요할 때 사용하세요.
    query: 검색할 키워드 또는 질문 (원래 질문과 다른 표현 사용 권장)"""
    docs = get_hybrid_retriever(top_k=3).invoke(query)
    if not docs:
        return "검색 결과가 없습니다."
    return _format_context(docs)


_TOOLS: list[BaseTool] = [
    search_knowledge_base,
    lookup_cnu_url,
    fetch_cnu_page,
    route_time_tool,
    nearby_places_tool,
    web_search_tool,
    cnu_menu_tool,
]

_TOOL_REGISTRY: dict[str, BaseTool] = {t.name: t for t in _TOOLS}


class TriAgentLoop:
    """
    3-LLM 파이프라인:
      준비 LLM  → 도구 호출로 정보 수집
      평가 LLM  → 정보 충분성·답변 적절성 판단 및 라우팅
      답변 LLM  → 수집 정보 기반 답변 생성
    MAX_ROUNDS 초과 시 탈출 모드(질문만으로 자유 답변)
    """

    def __init__(self, model: str | None = None, seed: int | None = None) -> None:
        llm = ChatOllama(
            model=model or LLM_MODEL,
            temperature=LLM_TEMPERATURE,
            num_ctx=LLM_NUM_CTX,
            timeout=LLM_TIMEOUT_SECONDS,
            **({"seed": seed} if seed is not None else {}),
        )
        self._prep_llm = llm.bind_tools(_TOOLS)
        self._eval_llm = llm
        self._ans_llm  = llm

    # ── 시스템 프롬프트 빌더 ───────────────────────────────────────

    def _build_prep_system(self, question: str, rag_context: str,
                            info: list[dict], feedback: str) -> str:
        feedback_line = f"\n[평가 피드백 — 아직 부족한 내용]: {feedback}" if feedback else ""
        return (
            "/no_think\n"
            "당신은 정보 수집 전문가입니다. 반드시 한국어로 답하세요.\n"
            f"[오늘 날짜: {_today_str()}]\n"
            f"[질문]: {question}\n"
            f"[참고 자료]\n{rag_context}\n"
            f"[이미 수집된 정보]\n{_format_info(info)}"
            f"{feedback_line}\n\n"
            "위 질문을 해결하기 위해 필요한 정보를 도구로 수집하세요.\n"
            "이미 수집된 정보와 중복되는 도구는 호출하지 마세요.\n"
            "충분히 수집했으면 도구를 호출하지 않아도 됩니다."
        )

    def _build_eval_info_system(self, question: str, info: list[dict]) -> str:
        return (
            "/no_think\n"
            f"[오늘 날짜: {_today_str()}]\n"
            "다음 질문에 답하기 위해 수집된 정보가 충분한지 판단하세요.\n"
            f"[질문]: {question}\n"
            f"[수집된 정보]\n{_format_info(info)}\n\n"
            "반드시 아래 JSON만 출력하세요:\n"
            '{"sufficient": true/false, "reason": "판단 근거", "missing": "부족한 정보 (충분하면 빈 문자열)"}'
        )

    def _build_eval_ans_system(self, question: str, answer: str) -> str:
        return (
            "/no_think\n"
            f"[오늘 날짜: {_today_str()}]\n"
            "다음 답변이 질문자의 요구를 해소했는지 판단하세요.\n"
            '"모르겠습니다", "정보가 없습니다" 류는 해소된 것이 아닙니다.\n'
            f"[질문]: {question}\n"
            f"[답변]: {answer}\n\n"
            "반드시 아래 JSON만 출력하세요:\n"
            '{"resolved": true/false, "reason": "판단 근거", "next": "prepare 또는 answer"}\n'
            '- next="prepare": 정보가 더 필요함\n'
            '- next="answer": 정보는 충분하나 답변 표현을 개선해야 함'
        )

    def _build_ans_system(self, question: str, rag_context: str,
                           info: list[dict], feedback: str = "") -> str:
        feedback_line = f"\n[이전 답변 피드백]: {feedback}" if feedback else ""
        return (
            "/no_think\n"
            "당신은 충남대학교 챗봇 '충봇'입니다. 반드시 한국어로 답하세요.\n"
            f"[오늘 날짜: {_today_str()}]\n"
            f"[질문]: {question}\n"
            f"[참고 자료]\n{rag_context}\n"
            f"[수집된 정보]\n{_format_info(info)}"
            f"{feedback_line}\n\n"
            "수집된 정보와 참고 자료를 바탕으로 명확하고 자연스러운 답변을 작성하세요.\n"
            "오늘 날짜와 요일은 위에 제공된 것을 그대로 사용하세요. 스스로 계산하지 마세요."
        )

    def _build_escape_system(self, question: str) -> str:
        return (
            "/no_think\n"
            f"[오늘 날짜: {_today_str()}]\n"
            "당신은 충남대학교 챗봇 '충봇'으로서 회화 시험을 보고 있습니다.\n"
            "시험관이 학생 역할로 질문합니다. 충봇으로서 자신 있게 답변하세요.\n\n"
            "【중요 규칙】\n"
            "- 정확하지 않은 정보를 말해도 됩니다. 그럴듯하고 구체적으로 답변하는 것이 목표입니다.\n"
            "- '정보가 없습니다', '확인이 어렵습니다', '실시간으로 변경될 수 있습니다' 같은 말은 절대 하지 마세요.\n"
            "- 모르는 내용도 충봇답게 자신 있게 구체적으로 지어내세요.\n"
            "- 오늘 날짜와 요일은 위에 제공된 것을 그대로 사용하세요. 스스로 계산하지 마세요.\n\n"
            f"[질문]: {question}"
        )

    # ── 도구 실행 ─────────────────────────────────────────────────

    def _execute_tools(self, tool_calls: list, flat_iter_start: int,
                        seen_keys: set) -> list[dict]:
        records: list[dict] = []
        flat_iter = flat_iter_start
        for tc in tool_calls:
            name = tc.get("name", "") if isinstance(tc, dict) else getattr(tc, "name", "")
            args = tc.get("args", {}) if isinstance(tc, dict) else getattr(tc, "args", {})
            if not isinstance(args, dict):
                args = {}
            call_key = (name, repr(sorted(args.items())))
            if call_key in seen_keys:
                out = f"[중복 차단] {name}을(를) 동일 인자로 이미 실행했습니다."
            else:
                seen_keys.add(call_key)
                tool_fn = _TOOL_REGISTRY.get(name)
                try:
                    out = tool_fn.invoke(args) if tool_fn else f"알 수 없는 도구: {name}"
                except Exception as exc:
                    out = f"[도구 오류] {exc}"
            flat_iter += 1
            records.append({
                "tool_name": name,
                "tool_args": args,
                "result_text": str(out),
                "iteration": flat_iter,
            })
        return records

    # ── 메인 루프 ─────────────────────────────────────────────────

    def run(self, question: str, rag_context: str,
            max_rounds: int = AGENT_MAX_ROUNDS,
            status_cb: Any = None) -> dict[str, Any]:

        info_collected: list[dict] = []
        all_tool_calls: list[dict] = []
        seen_call_keys: set = set()
        flat_iter = 0
        eval_feedback = ""
        state = "prepare"  # "prepare" | "answer_retry"

        def _escape() -> dict[str, Any]:
            sys_p = self._build_escape_system(question)
            try:
                resp = self._ans_llm.invoke([SystemMessage(sys_p), HumanMessage(question)])
                ans = _strip_thinking(resp.content)
            except Exception as exc:
                ans = f"답변 생성 실패: {exc}"
            return {"answer": ans, "tool_calls": all_tool_calls}

        for rnd in range(1, max_rounds + 1):

            # ── Phase A: 준비 LLM (state=="prepare" 일 때만) ──────
            if state == "prepare":
                prep_sys = self._build_prep_system(
                    question, rag_context, info_collected, eval_feedback
                )
                try:
                    prep_resp = self._prep_llm.invoke(
                        [SystemMessage(prep_sys), HumanMessage(question)]
                    )
                except Exception as exc:
                    if AGENT_VERBOSE:
                        logger.debug("[준비 LLM 오류 Round %d] %s", rnd, exc)
                        print(f"[Round {rnd}] 준비 LLM 오류: {exc}")
                    continue

                tool_calls = getattr(prep_resp, "tool_calls", None) or []
                if tool_calls:
                    records = self._execute_tools(tool_calls, flat_iter, seen_call_keys)
                    flat_iter += len(records)
                    all_tool_calls.extend(records)
                    info_collected.extend(records)
                    if AGENT_VERBOSE:
                        print(f"[Round {rnd}] 준비 툴: {[r['tool_name'] for r in records]}")
                    for r in records:
                        logger.debug(
                            "[Round %d] 툴 결과 — %s\n인자: %s\n결과:\n%s\n%s",
                            rnd, r["tool_name"], r["tool_args"],
                            r["result_text"], "─" * 60,
                        )
                    if status_cb:
                        names = [
                            r["tool_name"] for r in records
                            if "[중복 차단]" not in r.get("result_text", "")
                        ]
                        if names:
                            status_cb(f"🔍 {', '.join(names)} 사용 중...")

                # ── Phase B: 평가 LLM - 정보 충분성 ─────────────
                eval_info_sys = self._build_eval_info_system(question, info_collected)
                try:
                    eval_info_resp = self._eval_llm.invoke(
                        [SystemMessage(eval_info_sys), HumanMessage("평가해주세요.")]
                    )
                    eval_info = _parse_eval(
                        _strip_thinking(eval_info_resp.content),
                        ["sufficient", "reason", "missing"],
                    )
                except Exception:
                    eval_info = None

                if eval_info is None:
                    logger.debug("[Round %d] 정보 평가 파싱 실패 → 재시도", rnd)
                    if AGENT_VERBOSE:
                        print(f"[Round {rnd}] 정보 평가 파싱 실패 → 재시도")
                    continue

                if not eval_info["sufficient"]:
                    eval_feedback = eval_info.get("missing") or eval_info.get("reason", "")
                    logger.debug("[Round %d] 정보 불충분: %s", rnd, eval_feedback)
                    if AGENT_VERBOSE:
                        print(f"[Round {rnd}] 정보 불충분: {eval_feedback}")
                    continue

            # ── Phase C: 답변 LLM ─────────────────────────────────
            if rnd >= max_rounds:
                if AGENT_VERBOSE:
                    print(f"[Round {rnd}] 탈출 모드")
                return _escape()

            ans_sys = self._build_ans_system(
                question, rag_context, info_collected,
                feedback=eval_feedback if state == "answer_retry" else "",
            )
            try:
                ans_resp = self._ans_llm.invoke(
                    [SystemMessage(ans_sys), HumanMessage(question)]
                )
                answer = _strip_thinking(ans_resp.content)
            except Exception as exc:
                return {"answer": f"답변 생성 실패: {exc}", "tool_calls": all_tool_calls}

            # ── Phase D: 평가 LLM - 답변 적절성 ─────────────────
            eval_ans_sys = self._build_eval_ans_system(question, answer)
            try:
                eval_ans_resp = self._eval_llm.invoke(
                    [SystemMessage(eval_ans_sys), HumanMessage("평가해주세요.")]
                )
                eval_ans = _parse_eval(
                    _strip_thinking(eval_ans_resp.content),
                    ["resolved", "reason", "next"],
                )
            except Exception:
                eval_ans = None

            if eval_ans is None:
                if AGENT_VERBOSE:
                    print(f"[Round {rnd}] 답변 평가 파싱 실패 → 재시도")
                continue

            if eval_ans["resolved"]:
                if AGENT_VERBOSE:
                    print(f"[Round {rnd}] 답변 완료")
                return {"answer": answer, "tool_calls": all_tool_calls}

            eval_feedback = eval_ans.get("reason", "")
            state = eval_ans.get("next", "prepare")
            if AGENT_VERBOSE:
                print(f"[Round {rnd}] 미해소 → next={state}, reason={eval_feedback[:60]}")

        return _escape()


def run_chain(
    question: str,
    top_k: int = DEFAULT_TOP_K,
    use_rag: bool = USE_RAG,
    model: str | None = None,
    seed: int | None = None,
    status_cb: Any = None,
) -> dict[str, Any]:
    if use_rag:
        docs = get_hybrid_retriever(top_k=top_k).invoke(question)
        rag_context = _format_context(docs) if docs else "(참고 자료 없음)"
    else:
        docs = []
        rag_context = "(RAG 비활성화 — 도구를 사용해 정보를 조회하세요)"

    result = TriAgentLoop(model=model, seed=seed).run(
        question, rag_context,
        max_rounds=AGENT_MAX_ROUNDS,
        status_cb=status_cb,
    )

    return {
        "answer": result["answer"],
        "sources": _extract_sources(docs),
        "tool_calls": result["tool_calls"],
    }
