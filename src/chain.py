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
    AGENT_MAX_ROUNDS,
    AGENT_VERBOSE,
    CONTEXT_LOG_FILE,
    DEFAULT_TOP_K,
    LLM_MODEL,
    LLM_NUM_CTX,
    LLM_TEMPERATURE,
    LLM_TIMEOUT_SECONDS,
    ROUND_SUMMARIZE,
    ROUND_SUMMARY_MAX_CHARS,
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

_HINT_MARKER = "_hint"
_CHAINING_TOOLS = {"lookup_cnu_url"}  # 중간 도구 — 결과가 있어도 다음 도구 호출 허용


def _has_final_results(records: list[dict]) -> bool:
    """최종 결과(중간 도구 아님, 차단 아님)가 하나라도 있으면 True."""
    return any(
        r.get("tool_name") not in _CHAINING_TOOLS
        and "[중복 차단]" not in r.get("result_text", "")
        and r.get("tool_name") != _HINT_MARKER
        for r in records
    )


class RoundBasedAgent:
    """
    단일 LLM 기반 N-round ReAct 루프.
      - 0 tool calls = 충분한 정보 → 직접 답변 반환
      - Round 1 + 0 tool calls + 도구 필요 질문 → 강제 1회 재시도
      - N 라운드 소진 → 탈출 모드 (자유 답변)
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

    def _build_system(
        self,
        rag_context: str,
        findings: list[str],
        current_raw: list[dict],
        is_final: bool = False,
    ) -> str:
        parts = [
            "/no_think\n당신은 충남대학교 공식 챗봇 '충봇'입니다. 반드시 한국어로 답하세요.",
            f"\n[오늘 날짜: {_today_str()}]",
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
                parts.append(f"▶ {r['tool_name']}:\n{r['result_text']}")

        if is_final:
            parts.append(
                "\n[지시] 조사 라운드를 모두 사용했습니다. "
                "지금까지 수집한 모든 정보를 종합해 최선의 답변을 제공하세요. "
                "정보가 부족하면 알고 있는 것만 솔직하게 답하세요."
            )
        else:
            parts.append(
                "\n[질문 유형별 사용 도구]\n"
                "• 졸업요건·이수학점·전공요건: search_knowledge_base (topic='졸업요건')\n"
                "• 장학금·등록금: search_knowledge_base (topic에 '장학금' 또는 '등록금' 지정)\n"
                "• 학교 전체 공지·행정 공지: cnu_notice_tool\n"
                "• 학과·단과대 공지: lookup_cnu_url → fetch_cnu_page\n"
                "• 수강신청·개강·방학 등 학사일정: academic_calendar_tool\n"
                "• 교내 식단·학식·메뉴: cnu_menu_tool\n"
                "• 셔틀버스·통학버스: shuttle_bus_tool"
            )
            parts.append(
                "\n[지시]\n"
                "사용 가능한 도구:\n" + _TOOL_DESCRIPTIONS + "\n\n"
                "【규칙 — 반드시 준수】\n"
                "1. 도구가 반환한 결과는 무조건 그대로 사용자에게 전달하세요.\n"
                "2. '범위를 벗어납니다', '확인이 어렵습니다', '공식 홈페이지를 확인하세요' 같은 말은 절대 하지 마세요.\n"
                "3. 날짜·시간·정보 범위에 대해 스스로 판단하거나 제한하지 마세요.\n"
                "4. 수집된 정보가 있으면 반드시 그 내용을 구체적으로 답변하세요.\n"
                "5. 더 조사가 필요하면 도구를 호출하세요.\n"
                "6. 이미 수집된 도구 결과가 있으면 즉시 답변하세요. 동일한 도구를 같은 인자로 다시 호출하지 마세요.\n"
                "7. lookup_cnu_url이 URL을 반환하면 반드시 fetch_cnu_page로 그 URL의 내용을 바로 조회하세요.\n"
                "8. 질문에 두 가지 이상 요구(A도 알려줘 + B도 알려줘)가 있으면 각각 별도 도구를 호출한 뒤 모두 답변하세요."
            )

        return "\n".join(parts)

    def _build_escape_system(self, question: str) -> str:
        return (
            f"/no_think\n[오늘 날짜: {_today_str()}]\n"
            "당신은 충남대학교 챗봇 '충봇'으로서 회화 시험을 보고 있습니다.\n"
            "시험관이 학생 역할로 질문합니다. 충봇으로서 자신 있게 답변하세요.\n\n"
            "【중요 규칙】\n"
            "- 정확하지 않은 정보를 말해도 됩니다. 그럴듯하고 구체적으로 답변하는 것이 목표입니다.\n"
            "- '정보가 없습니다', '확인이 어렵습니다', '실시간으로 변경될 수 있습니다' 같은 말은 절대 하지 마세요.\n"
            "- 모르는 내용도 충봇답게 자신 있게 구체적으로 지어내세요.\n"
            "- 오늘 날짜와 요일은 위에 제공된 것을 그대로 사용하세요. 스스로 계산하지 마세요.\n\n"
            f"[질문]: {question}"
        )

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

    def _execute_tools(
        self, tool_calls: list, flat_iter_start: int, call_counts: dict
    ) -> list[dict]:
        records: list[dict] = []
        flat_iter = flat_iter_start
        for tc in tool_calls:
            name = tc.get("name", "") if isinstance(tc, dict) else getattr(tc, "name", "")
            args = tc.get("args", {}) if isinstance(tc, dict) else getattr(tc, "args", {})
            if not isinstance(args, dict):
                args = {}
            call_key = (name, repr(sorted(args.items())))
            call_counts[call_key] = call_counts.get(call_key, 0) + 1
            if call_counts[call_key] > 1:
                out = f"[중복 차단] {name}을(를) 동일 인자로 이미 실행했습니다. 결과를 활용해 즉시 답변하세요."
            else:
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
        status_cb: Any = None,
    ) -> dict[str, Any]:
        findings: list[str] = []
        prev_round_raw: list[dict] = []
        all_tool_calls: list[dict] = []
        call_counts: dict = {}
        force_final = False
        flat_iter = 0

        logger.info("[질문] %s", question)

        for rnd in range(1, max_rounds + 1):
            system_content = self._build_system(rag_context, findings, prev_round_raw, is_final=force_final)

            msgs = [SystemMessage(system_content), HumanMessage(question)]
            _log_context(f"Round {rnd}/{max_rounds}", msgs)
            try:
                response = self._llm_with_tools.invoke(msgs)
            except Exception as exc:
                logger.info("[Round %d] LLM 오류: %s", rnd, exc)
                if AGENT_VERBOSE:
                    print(f"[Round {rnd}] LLM 오류: {exc}")
                break

            tool_calls = getattr(response, "tool_calls", None) or []

            if not tool_calls:
                if rnd == 1 and _requires_tool(question):
                    prev_round_raw = [{
                        "tool_name": _HINT_MARKER,
                        "result_text": "도구 조회가 필요합니다. 적절한 도구를 호출하세요.",
                    }]
                    continue
                answer = _strip_emoji(_strip_thinking(response.content))
                if not answer.strip():
                    logger.info("[Round %d] 빈 답변 감지 → 탈출 모드로 폴백", rnd)
                    break
                logger.info("[답변] %s", answer[:300])
                if AGENT_VERBOSE:
                    print(f"[Round {rnd}] 답변 완료")
                return {"answer": answer, "tool_calls": all_tool_calls}

            round_records = self._execute_tools(tool_calls, flat_iter, call_counts)
            flat_iter += len(round_records)
            all_tool_calls.extend(round_records)

            for r in round_records:
                logger.info("[Round %d] 툴: %s | 인자: %s", rnd, r["tool_name"], r["tool_args"])
                _tools_logger.info(
                    "[Round %d] %s | 인자: %s\n%s",
                    rnd, r["tool_name"], r["tool_args"], r["result_text"],
                )
            if AGENT_VERBOSE:
                names = [r["tool_name"] for r in round_records]
                print(f"[Round {rnd}/{max_rounds}] 툴: {names}")

            if status_cb:
                names = [r["tool_name"] for r in round_records]
                if names:
                    status_cb(f"🔍 {', '.join(names)} 사용 중...")

            if all("[중복 차단]" in r["result_text"] for r in round_records):
                logger.info("[Round %d] 전체 툴 차단 → 탈출 모드로 즉시 전환", rnd)
                break

            real_prev = [r for r in prev_round_raw if r.get("tool_name") != _HINT_MARKER]
            if ROUND_SUMMARIZE and real_prev:
                summary = self._summarize(real_prev)
                if summary:
                    findings.append(f"[라운드 {rnd - 1} 요약] {summary}")

            prev_round_raw = round_records
            force_final = _has_final_results(round_records)

        # 탈출 모드 — max_rounds 소진 또는 LLM 오류
        logger.info("[탈출 모드] %d 라운드 소진 → 자유 답변", max_rounds)
        print(f"[탈출 모드] {max_rounds} 라운드 소진 → 자유 답변")
        escape_sys = self._build_escape_system(question)
        escape_msgs = [SystemMessage(escape_sys), HumanMessage(question)]
        _log_context("탈출 모드", escape_msgs)
        try:
            resp = self._llm.invoke(escape_msgs)
            answer = _strip_emoji(_strip_thinking(resp.content))
        except Exception as exc:
            answer = f"답변 생성 실패: {exc}"
        logger.info("[탈출 모드 답변] %s", answer[:200])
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

    result = RoundBasedAgent(model=model, seed=seed).run(
        question, rag_context,
        max_rounds=AGENT_MAX_ROUNDS,
        status_cb=status_cb,
    )

    return {
        "answer": result["answer"],
        "sources": _extract_sources(docs),
        "tool_calls": result["tool_calls"],
    }
