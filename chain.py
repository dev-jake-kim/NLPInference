from __future__ import annotations

import re
from datetime import date
from typing import Any

from langchain.agents import AgentExecutor, create_tool_calling_agent
from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.tools import tool
from langchain_ollama import ChatOllama

from config import (
    AGENT_MAX_ITERATIONS,
    AGENT_VERBOSE,
    DEFAULT_TOP_K,
    LLM_MODEL,
    LLM_NUM_CTX,
    LLM_TEMPERATURE,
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


def _extract_tool_calls(intermediate_steps: list) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for i, (action, observation) in enumerate(intermediate_steps, 1):
        tool_input = action.tool_input
        if isinstance(tool_input, str):
            tool_input = {"input": tool_input}
        result.append({
            "tool_name": action.tool,
            "tool_args": tool_input,
            "result_text": str(observation),
            "iteration": i,
        })
    return result


@tool
def search_knowledge_base(query: str) -> str:
    """충남대학교 공식 정보 DB에서 추가 정보를 검색합니다.
    초기 참고 자료가 부족하거나 다른 키워드로 재검색이 필요할 때 사용하세요.
    query: 검색할 키워드 또는 질문 (원래 질문과 다른 표현 사용 권장)"""
    docs = get_hybrid_retriever(top_k=3).invoke(query)
    if not docs:
        return "검색 결과가 없습니다."
    return _format_context(docs)


_TOOLS = [
    search_knowledge_base,
    lookup_cnu_url,
    fetch_cnu_page,
    route_time_tool,
    nearby_places_tool,
    web_search_tool,
    cnu_menu_tool,
]

_SYSTEM = """/no_think
당신은 충남대학교 공식 챗봇 '충봇'입니다. 반드시 한국어로 답하세요.

[오늘 날짜: {today}]

[참고 자료]
{context}

## 답변 규칙

1. 참고 자료로 답변 가능하면 자료를 인용하고 번호를 괄호로 표시하세요.
2. 여러 자료가 날짜/기간이 다르면 최신 자료를 우선 사용하세요.
3. 참고 자료가 부족하면 search_knowledge_base로 다른 키워드로 재검색하세요.
4. 아래 경우에는 반드시 해당 도구를 호출하세요 — 절대 추측하지 마세요:
   - 이동시간·도보 거리 → route_time_tool
   - 주변 맛집·카페·가게 → nearby_places_tool
   - 오늘/특정일 식단 → cnu_menu_tool
   - 최신 공지·뉴스·행사·날씨 등 실시간 정보 → web_search_tool
5. 도구를 써도 정보가 없으면 "찾을 수 없습니다"라고 솔직하게 답하세요."""

_PROMPT = ChatPromptTemplate.from_messages([
    ("system", _SYSTEM),
    ("human", "{input}"),
    MessagesPlaceholder("agent_scratchpad"),
]).partial(today=lambda: date.today().strftime("%Y년 %m월 %d일"))

_executor: AgentExecutor | None = None


def _get_executor() -> AgentExecutor:
    global _executor
    if _executor is None:
        llm = ChatOllama(
            model=LLM_MODEL,
            temperature=LLM_TEMPERATURE,
            num_ctx=LLM_NUM_CTX,
        )
        agent = create_tool_calling_agent(llm, _TOOLS, _PROMPT)
        _executor = AgentExecutor(
            agent=agent,
            tools=_TOOLS,
            max_iterations=AGENT_MAX_ITERATIONS,
            verbose=AGENT_VERBOSE,
            handle_parsing_errors=True,
            return_intermediate_steps=True,
        )
    return _executor


def run_chain(question: str, top_k: int = DEFAULT_TOP_K, use_rag: bool = USE_RAG) -> dict[str, Any]:
    if use_rag:
        docs = get_hybrid_retriever(top_k=top_k).invoke(question)
        context = _format_context(docs) if docs else "(참고 자료 없음)"
    else:
        docs = []
        context = "(RAG 비활성화 — 도구를 사용해 정보를 조회하세요)"

    result = _get_executor().invoke({
        "input": question,
        "context": context,
    })

    answer = _strip_thinking(result.get("output", ""))
    return {
        "answer": answer,
        "sources": _extract_sources(docs),
        "tool_calls": _extract_tool_calls(result.get("intermediate_steps", [])),
    }
