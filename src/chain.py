from __future__ import annotations

import re
from datetime import date
from typing import Any

from langchain_core.documents import Document
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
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
    ROUND_SUMMARY_MAX_CHARS,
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
_URL_RE = re.compile(r"https?://\S+")


def _strip_thinking(text: str) -> str:
    return _THINK_RE.sub("", text).strip()


def _format_context(docs: list[Document]) -> str:
    sections: list[str] = []
    for i, doc in enumerate(docs, 1):
        meta = doc.metadata
        title = meta.get("title", "")
        url = meta.get("url", "")
        fetched_at = meta.get("fetched_at") or "알 수 없음"
        enriched_at = meta.get("enriched_at") or "알 수 없음"
        facts = key_facts_to_text(parse_key_facts(meta.get("key_facts_json")))
        fact_line = f"\n핵심 정보: {facts}" if facts else ""
        sections.append(
            f"[{i}] {title} ({url})\n"
            f"수집 시각: {fetched_at}\n"
            f"가공 시각: {enriched_at}\n"
            f"{doc.page_content}{fact_line}"
        )
    return "\n\n".join(sections)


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


# Heuristic: question types that require at least one tool call
_TOOL_KEYWORDS = (
    "분", "걸려", "이동", "도보", "거리", "시간",
    "식단", "메뉴", "점심", "저녁", "아침", "식사",
    "공지", "최신", "최근", "홈페이지",
    "맛집", "카페", "편의점", "식당", "주변",
    "날씨", "뉴스", "행사", "연예인", "찾아",
)


def _requires_tool(question: str) -> bool:
    return any(kw in question for kw in _TOOL_KEYWORDS)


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

_TOOL_DESCRIPTIONS = "\n".join(
    f"- {t.name}: {(t.description or '').split(chr(10))[0]}" for t in _TOOLS
)

_HINT_MARKER = "_hint"


class RoundBasedAgent:
    """
    Explicit N-round loop:
      Round 1..N: native tool-calling LLM → execute tools → summarize previous round
      0 tool calls returned = sufficient (JUDGE replaced by native signal)
      Guard: round 1 + 0 tool calls + tool-required question → force one more round
      N exceeded → forced ANSWER (never give up)
    """

    def __init__(self, model: str | None = None, seed: int | None = None) -> None:
        llm = ChatOllama(
            model=model or LLM_MODEL,
            temperature=LLM_TEMPERATURE,
            num_ctx=LLM_NUM_CTX,
            timeout=LLM_TIMEOUT_SECONDS,
            **({"seed": seed} if seed is not None else {}),
        )
        self._llm_with_tools = llm.bind_tools(_TOOLS)
        self._llm = llm  # no tools — for summarize and forced answer

    def _build_system(
        self,
        rag_context: str,
        findings: list[str],
        current_raw: list[dict],
        all_tool_calls: list[dict],
        is_final: bool = False,
    ) -> str:
        _today = date.today()
        _DAYS_KO = ["월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일"]
        today = f"{_today.strftime('%Y년 %m월 %d일')} ({_DAYS_KO[_today.weekday()]})"
        parts = [
            "/no_think",
            "당신은 충남대학교 공식 챗봇 '충봇'입니다. 반드시 한국어로 답하세요.",
            f"\n[오늘 날짜: {today}]",
            f"\n[참고 자료]\n{rag_context}",
        ]

        if findings:
            parts.append("\n[이전 라운드 조사 결과]")
            parts.extend(findings)

        if current_raw:
            parts.append("\n[이번 라운드 수집 정보]")
            for r in current_raw:
                if r.get("tool_name") == _HINT_MARKER:
                    continue
                preview = r["result_text"][:600].replace("\n", " ")
                parts.append(f"▶ {r['tool_name']}: {preview}")

        if is_final:
            parts.append(
                "\n[지시] 조사 라운드를 모두 사용했습니다. "
                "지금까지 수집한 모든 정보를 종합해 최선의 답변을 제공하세요. "
                "정보가 부족하면 알고 있는 것만 솔직하게 답하세요."
            )
        else:
            # P1: track every (tool, args) call across ALL rounds, not just the previous one
            seen_real = [r for r in all_tool_calls if r.get("tool_name") != _HINT_MARKER]
            already = ""
            if seen_real:
                seen_display: set[str] = set()
                display_lines: list[str] = []
                for r in seen_real:
                    args = r.get("tool_args", {})
                    args_str = ", ".join(f"{k}={repr(v)[:40]}" for k, v in sorted(args.items()))
                    line = f"  · {r['tool_name']}({args_str})"
                    if line not in seen_display:
                        seen_display.add(line)
                        display_lines.append(line)
                already = "\n이미 호출한 도구 (전 라운드 포함, 동일 인자 재호출 금지):\n" + "\n".join(display_lines) + "\n"

            # P2/P3: if previous round found a URL via lookup_cnu_url but it hasn't been fetched yet,
            # inject a mandatory instruction to call fetch_cnu_page
            fetched_urls = {
                r.get("tool_args", {}).get("url", "")
                for r in all_tool_calls if r.get("tool_name") == "fetch_cnu_page"
            }
            unfetched: list[str] = []
            for r in current_raw:
                if r.get("tool_name") == "lookup_cnu_url" and "http" in r.get("result_text", ""):
                    for url in _URL_RE.findall(r["result_text"]):
                        if url not in fetched_urls:
                            unfetched.append(url)
            url_hint = ""
            if unfetched:
                url_hint = (
                    "\n[필수] 이전 라운드에서 아래 URL을 찾았습니다. "
                    "이번 라운드에서 반드시 fetch_cnu_page를 호출하세요:\n"
                    + "\n".join(f"  {u}" for u in unfetched[:5]) + "\n"
                )

            parts.append(
                "\n[지시]\n"
                "사용 가능한 도구:\n" + _TOOL_DESCRIPTIONS + "\n" + already + url_hint +
                "\n규칙:\n"
                "1. [이번 라운드 수집 정보]와 [이전 라운드 조사 결과]에 답변에 필요한 정보가 모두 있으면 "
                "   도구를 호출하지 말고 즉시 답변하세요.\n"
                "2. 아직 필요한 정보가 없을 때만 새로운 도구를 호출하세요.\n"
                "3. 도구 결과가 없거나 찾을 수 없으면 솔직하게 말하세요.\n"
                "4. lookup_cnu_url로 URL을 찾았으면 반드시 다음 라운드에서 fetch_cnu_page를 호출해 내용을 확인하세요.\n"
                "5. 연락처·전화번호·이메일은 fetch_cnu_page로 확인한 내용만 제공하세요. 확인되지 않은 연락처는 예시로도 절대 생성하지 마세요.\n"
                "6. 이동 시간·거리·걸리는 시간에 관한 질문은 반드시 route_time_tool을 호출해 얻은 결과로만 답하세요. 추측하지 마세요.\n"
                "7. 복합 질문(여러 하위 요구 포함)은 모든 하위 요구를 빠짐없이 답변에 포함했는지 마지막에 확인하세요."
            )

        return "\n".join(parts)

    def _summarize(self, records: list[dict]) -> str:
        real = [r for r in records if r.get("tool_name") != _HINT_MARKER]
        if not real:
            return ""
        tool_results = "\n".join(
            f"[{r['tool_name']}]\n{r['result_text'][:400]}" for r in real
        )
        prompt = (
            "/no_think\n"
            "아래 도구 실행 결과의 핵심 사실만 400자 이내로 요약하세요. "
            "한국어, 줄글.\n\n" + tool_results
        )
        try:
            resp = self._llm.invoke([HumanMessage(prompt)])
            return _strip_thinking(resp.content)[:ROUND_SUMMARY_MAX_CHARS]
        except Exception:
            return tool_results[:ROUND_SUMMARY_MAX_CHARS]

    def _execute_tools(self, tool_calls: list, flat_iter_start: int, seen_keys: set) -> list[dict]:
        records: list[dict] = []
        flat_iter = flat_iter_start
        for tc in tool_calls:
            name = tc.get("name", "") if isinstance(tc, dict) else getattr(tc, "name", "")
            args = tc.get("args", {}) if isinstance(tc, dict) else getattr(tc, "args", {})
            if not isinstance(args, dict):
                args = {}

            call_key = (name, repr(sorted(args.items())))
            if call_key in seen_keys:
                out = f"[중복 차단] {name}을(를) 동일 인자로 이미 실행했습니다. 새 도구나 다른 인자를 사용하세요."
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

    def run(
        self,
        question: str,
        rag_context: str,
        max_rounds: int = AGENT_MAX_ROUNDS,
        status_cb: Any = None,  # Callable[[str], None] | None
    ) -> dict[str, Any]:
        findings: list[str] = []
        prev_round_raw: list[dict] = []
        all_tool_calls: list[dict] = []
        flat_iter = 0
        seen_call_keys: set = set()

        for rnd in range(1, max_rounds + 1):
            system_content = self._build_system(rag_context, findings, prev_round_raw, all_tool_calls)
            messages = [SystemMessage(system_content), HumanMessage(question)]

            try:
                response = self._llm_with_tools.invoke(messages)
            except Exception as exc:
                findings.append(f"[라운드 {rnd} LLM 오류] {exc}")
                break

            tool_calls = getattr(response, "tool_calls", None) or []

            if not tool_calls:
                # 0 tool calls at round 1 for a tool-required question → one retry
                if rnd == 1 and _requires_tool(question):
                    prev_round_raw = [{
                        "tool_name": _HINT_MARKER,
                        "result_text": "도구 조회가 필요합니다. 적절한 도구를 호출하세요.",
                    }]
                    continue
                # sufficient — return the direct answer
                return {
                    "answer": _strip_thinking(response.content),
                    "tool_calls": all_tool_calls,
                }

            # Execute tools
            round_records = self._execute_tools(tool_calls, flat_iter, seen_call_keys)
            flat_iter += len(round_records)
            all_tool_calls.extend(round_records)

            if AGENT_VERBOSE:
                names = [r["tool_name"] for r in round_records]
                print(f"[Round {rnd}/{max_rounds}] tools: {names}")
            if status_cb:
                real_names = [r["tool_name"] for r in round_records if r.get("tool_name") != _HINT_MARKER]
                if real_names:
                    status_cb(f"🔍 {', '.join(real_names)} 사용 중...")

            # Summarize the previous round before overwriting it
            real_prev = [r for r in prev_round_raw if r.get("tool_name") != _HINT_MARKER]
            if real_prev:
                summary = self._summarize(real_prev)
                findings.append(f"[라운드 {rnd - 1} 요약] {summary}")

            prev_round_raw = round_records

        # N rounds exceeded (or LLM error broke early) → forced answer
        real_prev = [r for r in prev_round_raw if r.get("tool_name") != _HINT_MARKER]
        if real_prev:
            summary = self._summarize(real_prev)
            findings.append(f"[마지막 라운드 요약] {summary}")

        system_content = self._build_system(
            rag_context, findings, [], all_tool_calls, is_final=True
        )
        messages = [SystemMessage(system_content), HumanMessage(question)]
        try:
            response = self._llm.invoke(messages)
            answer = _strip_thinking(response.content)
        except Exception as exc:
            answer = f"답변 생성 중 오류: {exc}"

        return {"answer": answer, "tool_calls": all_tool_calls}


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

    result = RoundBasedAgent(model=model, seed=seed).run(question, rag_context, max_rounds=AGENT_MAX_ROUNDS, status_cb=status_cb)

    return {
        "answer": result["answer"],
        "sources": _extract_sources(docs),
        "tool_calls": result["tool_calls"],
    }
