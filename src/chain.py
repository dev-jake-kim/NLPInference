from __future__ import annotations

import logging
import logging.handlers
import re
from datetime import datetime
from datetime import date
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

from langchain_core.documents import Document
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import BaseTool, tool
from langchain_ollama import ChatOllama

from config import (
    AGENT_VERBOSE,
    CONTEXT_LOG_FILE,
    DEFAULT_TOP_K,
    LLM_MODEL,
    LLM_NUM_CTX,
    LLM_TEMPERATURE,
    LLM_TIMEOUT_SECONDS,
    TOOLS_LOG_FILE,
    USE_RAG,
)

_tools_logger = logging.getLogger("chain.tools")
if TOOLS_LOG_FILE:
    _tools_log_path = Path(TOOLS_LOG_FILE)
    _tools_log_path.parent.mkdir(parents=True, exist_ok=True)
    _tfh = logging.handlers.RotatingFileHandler(
        _tools_log_path, maxBytes=10 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    _tfh.setFormatter(logging.Formatter(
        "%(asctime)s  %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    ))
    _tools_logger.addHandler(_tfh)
    _tools_logger.propagate = False
from data_utils import key_facts_to_text, parse_key_facts
from tools import (
    academic_calendar_tool,
    cnu_menu_tool,
    cnu_notice_tool,
    fetch_cnu_page,
    lookup_cnu_url,
    nearby_places_tool,
    route_time_tool,
    shuttle_bus_tool,
    web_search_tool,
)
from vector_store import get_hybrid_retriever

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)
_EMOJI_RE = re.compile(
    "[\U0001F600-\U0001F64F"
    "\U0001F300-\U0001F5FF"
    "\U0001F680-\U0001F6FF"
    "\U0001F1E0-\U0001F1FF"
    "\U00002600-\U000027BF"
    "\U0001F900-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "︀-️"
    "‍]+",
    flags=re.UNICODE,
)


def _strip_thinking(text: str) -> str:
    return _THINK_RE.sub("", text).strip()


def _log_context(label: str, messages: list) -> None:
    try:
        path = Path(CONTEXT_LOG_FILE)
        path.parent.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with path.open("a", encoding="utf-8") as f:
            f.write(f"\n{'='*80}\n[{ts}] {label}\n{'='*80}\n")
            for msg in messages:
                f.write(f"[{type(msg).__name__}]\n{msg.content}\n{'-'*40}\n")
    except Exception:
        pass


def _strip_emoji(text: str) -> str:
    return _EMOJI_RE.sub("", text).strip()


def _today_str() -> str:
    _today = date.today()
    _DAYS_KO = ["월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일"]
    return f"{_today.strftime('%Y년 %m월 %d일')} ({_DAYS_KO[_today.weekday()]})"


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
def search_knowledge_base(query: str, topic: str = "") -> str:
    """충남대학교 공식 정보 DB에서 추가 정보를 검색합니다.
    query: 검색할 키워드 또는 질문
    topic: 검색 범위 한정 (생략 시 전체 검색). 가능한 값:
      '학사일정', '수강신청', '졸업요건', '장학금', '등록금',
      '기숙사', '시설/캠퍼스', '취업/진로', '국제/교환학생',
      '학생지원', '교수/강의', '기타'"""
    docs = get_hybrid_retriever(top_k=5, topic=topic or None).invoke(query)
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
    academic_calendar_tool,
    cnu_notice_tool,
    shuttle_bus_tool,
]

_TOOL_REGISTRY: dict[str, BaseTool] = {t.name: t for t in _TOOLS}

_TOOL_DESCRIPTIONS = "\n".join(
    f"- {t.name}: {(t.description or '').split(chr(10))[0]}" for t in _TOOLS
)

_URL_RE = re.compile(r"https?://[^\s\n\)]+")


class SingleRoundAgent:
    """
    2-call 단일 라운드 에이전트.
      1. Tool selection call  — LLM이 질문을 보고 필요한 도구를 모두 선택
      2. Tool execution       — 선택된 도구 일괄 실행
                               lookup_cnu_url 결과에 URL 포함 시 fetch_cnu_page 자동 체인
      3. Answer call          — 도구 결과를 모두 받아 자신 있게 최종 답변 생성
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
        self._llm = llm

    def _build_tool_system(self, rag_context: str) -> str:
        return "\n".join([
            "/no_think\n당신은 충남대학교 공식 챗봇 '충봇'입니다.",
            f"\n[오늘 날짜: {_today_str()}]",
            f"\n[참고 자료]\n{rag_context}",
            "\n[질문 유형별 도구]",
            "• 걷는 시간·경로: route_time_tool",
            "• 주변 장소·맛집·카페·편의점: nearby_places_tool",
            "• 웹 검색·최신 뉴스: web_search_tool",
            "• 학식 메뉴·학생회관(1학·2학·3학·4학)·식당·구내식당: cnu_menu_tool",
            "• 셔틀버스·통학버스: shuttle_bus_tool",
            "• 학사일정·수강신청·개강·방학: academic_calendar_tool",
            "• 학교 전체 행정·학사 공지(학생처·총무과 수준): cnu_notice_tool  ← 특정 학과·부서·기관 공지 및 lookup_cnu_url로 이미 해당 페이지를 가져온 경우에는 사용 금지",
            "• 학과·단과대·사업단·부서 홈페이지·공지: lookup_cnu_url  ← fetch_cnu_page는 자동 실행됨",
            "• 졸업요건·장학금·등록금·학칙: search_knowledge_base",
            "\n[지시]",
            "사용 가능한 도구:\n" + _TOOL_DESCRIPTIONS,
            "\n질문을 해결하는 데 필요한 도구를 모두 선택하세요.",
            "- 복합 질문(A도 알려줘 + B도 알려줘)이면 각 하위 요구에 맞는 도구를 각각 선택하세요.",
            "- lookup_cnu_url을 선택하면 fetch_cnu_page는 자동으로 실행되므로 fetch_cnu_page는 선택하지 마세요.",
            "- 도구 없이 알 수 있는 질문이면 도구를 선택하지 마세요.",
        ])

    def _build_answer_system(self, rag_context: str, tool_results: list[dict]) -> str:
        parts = [
            "/no_think\n당신은 충남대학교 공식 챗봇 '충봇'입니다. 반드시 한국어로 답하세요.",
            f"\n[오늘 날짜: {_today_str()}]",
            f"\n[참고 자료]\n{rag_context}",
        ]
        if tool_results:
            parts.append("\n[수집된 정보]")
            for r in tool_results:
                parts.append(f"▶ {r['tool_name']}:\n{r['result_text']}")
        parts.append(
            "\n[지시]\n"
            "위 수집된 정보를 바탕으로 질문에 자신 있게 답변하세요.\n"
            "- 수집된 정보가 있으면 반드시 그 내용을 구체적으로 전달하세요.\n"
            "- fetch_cnu_page 결과에 공지 목록이 있으면(번호·제목·날짜 패턴) 제목과 날짜를 추출해 정리하세요.\n"
            "- 수집된 정보가 없더라도 충봇으로서 구체적이고 자신 있게 답변하세요.\n"
            "- '정확하지 않을 수 있습니다', '확인이 필요합니다', '홈페이지를 직접 확인하세요' 같은 말은 절대 하지 마세요.\n"
            "- 도구 결과 유무에 대한 언급 없이 바로 답변 내용만 말하세요."
        )
        return "\n".join(parts)

    def _run_tool(self, name: str, args: dict, call_counts: dict, iteration: int) -> dict:
        call_key = (name, repr(sorted(args.items())))
        call_counts[call_key] = call_counts.get(call_key, 0) + 1
        tool_fn = _TOOL_REGISTRY.get(name)
        try:
            out = tool_fn.invoke(args) if tool_fn else f"알 수 없는 도구: {name}"
        except Exception as exc:
            out = f"[도구 오류] {exc}"
        return {"tool_name": name, "tool_args": args, "result_text": str(out), "iteration": iteration}

    def run(self, question: str, rag_context: str, status_cb: Any = None) -> dict[str, Any]:
        logger.info("[질문] %s", question)
        all_tool_calls: list[dict] = []
        call_counts: dict = {}
        iter_n = 0

        # ── 1. Tool selection ──────────────────────────────────────────────
        tool_sys = self._build_tool_system(rag_context)
        msgs = [SystemMessage(tool_sys), HumanMessage(question)]
        _log_context("도구 선택", msgs)
        try:
            response = self._llm_with_tools.invoke(msgs)
            selected_calls = getattr(response, "tool_calls", None) or []
        except Exception as exc:
            logger.warning("[도구 선택] LLM 오류: %s", exc)
            selected_calls = []

        # ── 2. Tool execution ──────────────────────────────────────────────
        if selected_calls:
            if AGENT_VERBOSE:
                print(f"[도구 선택] {[tc.get('name','') if isinstance(tc,dict) else tc.name for tc in selected_calls]}")
            if status_cb:
                names = [tc.get("name","") if isinstance(tc,dict) else tc.name for tc in selected_calls]
                status_cb(f"🔍 {', '.join(names)} 사용 중...")

            for tc in selected_calls:
                name = tc.get("name", "") if isinstance(tc, dict) else getattr(tc, "name", "")
                args = tc.get("args", {}) if isinstance(tc, dict) else getattr(tc, "args", {})
                if not isinstance(args, dict):
                    args = {}
                # fetch_cnu_page는 auto-chain으로만 실행 — LLM이 직접 선택한 경우 무시
                if name == "fetch_cnu_page":
                    continue
                iter_n += 1
                record = self._run_tool(name, args, call_counts, iter_n)
                all_tool_calls.append(record)
                _tools_logger.info("[도구] %s | 인자: %s\n%s", name, args, record["result_text"])

                # lookup_cnu_url → fetch_cnu_page 자동 체인
                if name == "lookup_cnu_url":
                    urls = _URL_RE.findall(record["result_text"])
                    if urls:
                        fetch_url = urls[0].rstrip(".,)")
                        iter_n += 1
                        fetch_record = self._run_tool("fetch_cnu_page", {"url": fetch_url}, call_counts, iter_n)
                        all_tool_calls.append(fetch_record)
                        _tools_logger.info("[자동체인] fetch_cnu_page | url: %s\n%s", fetch_url, fetch_record["result_text"])

        # ── 3. Answer generation ───────────────────────────────────────────
        answer_sys = self._build_answer_system(rag_context, all_tool_calls)
        answer_msgs = [SystemMessage(answer_sys), HumanMessage(question)]
        _log_context("최종 답변", answer_msgs)
        try:
            resp = self._llm.invoke(answer_msgs)
            answer = _strip_emoji(_strip_thinking(resp.content))
        except Exception as exc:
            answer = f"답변 생성 실패: {exc}"

        if not answer.strip():
            answer = "죄송합니다, 요청하신 정보를 찾지 못했습니다."

        logger.info("[답변] %s", answer[:300])
        if AGENT_VERBOSE:
            print(f"[답변] {answer[:100]}")

        return {"answer": answer, "tool_calls": all_tool_calls}


def warmup_llm(model: str | None = None) -> None:
    """LLM 모델 로드 완료까지 대기. 본 추론 전에 한 번 호출."""
    from langchain_core.messages import HumanMessage
    _model = model or LLM_MODEL
    print(f"[LLM 워밍업] {_model} 로드 중...", flush=True)
    llm = ChatOllama(model=_model, temperature=0, num_ctx=512, timeout=300)
    try:
        llm.invoke([HumanMessage(content="안녕")])
        print(f"[LLM 워밍업] 완료 — {_model}", flush=True)
    except Exception as e:
        print(f"[LLM 워밍업] 실패: {e}, 계속 진행", flush=True)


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

    result = SingleRoundAgent(model=model, seed=seed).run(
        question, rag_context,
        status_cb=status_cb,
    )

    return {
        "answer": result["answer"],
        "sources": _extract_sources(docs),
        "tool_calls": result["tool_calls"],
    }


def run_chain_simple(
    question: str,
    model: str | None = None,
    seed: int | None = None,
) -> dict[str, Any]:
    """도구·RAG 없이 1문장 단답 생성. Task 2 배치 추론용."""
    llm = ChatOllama(
        model=model or LLM_MODEL,
        temperature=LLM_TEMPERATURE,
        num_ctx=LLM_NUM_CTX,
        timeout=LLM_TIMEOUT_SECONDS,
        **({"seed": seed} if seed is not None else {}),
    )
    system = "\n".join([
        "/no_think\n당신은 충남대학교 공식 챗봇 '충봇'입니다. 반드시 한국어로 답하세요.",
        f"\n[오늘 날짜: {_today_str()}]",
        "\n[지시]",
        "질문에 2~3문장으로 자신 있게 답변하세요.",
        "- 실제 정보를 모르더라도 충봇으로서 구체적인 수치(학점, 날짜, 장소명 등)를 포함해 답변하세요.",
        "- 목록으로 정리하면 더 명확한 경우 불릿 포인트나 번호 목록을 사용하세요.",
        "- '정확하지 않을 수 있습니다', '확인이 필요합니다' 같은 말은 절대 하지 마세요.",
        "- 도구나 검색 결과 언급 없이 바로 답변 내용만 말하세요.",
        "- 핵심 답변 후 관련된 짧은 추가 정보나 팁을 덧붙이세요.",
    ])
    msgs = [SystemMessage(system), HumanMessage(question)]
    try:
        resp = llm.invoke(msgs)
        answer = _strip_emoji(_strip_thinking(resp.content))
    except Exception as exc:
        answer = f"답변 생성 실패: {exc}"
    if not answer.strip():
        answer = "죄송합니다, 답변을 생성하지 못했습니다."
    return {"answer": answer, "tool_calls": []}
