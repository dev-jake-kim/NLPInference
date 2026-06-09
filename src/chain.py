from __future__ import annotations

import logging
import logging.handlers
import re
from datetime import datetime
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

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
    JUDGE_ENABLED,
    LLM_MODEL,
    LLM_NUM_CTX,
    LLM_TEMPERATURE,
    LLM_TIMEOUT_SECONDS,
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


@tool
def search_knowledge_base(query: str = "", topic: str = "") -> str:
    """충남대학교 공식 정보 DB에서 추가 정보를 검색합니다.
    query: 검색할 키워드 또는 질문 (생략 시 topic 범위 전체 검색)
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


# ── Pydantic 스키마 ────────────────────────────────────────────────────────────

class ToolCallSpec(BaseModel):
    tool_name: str = Field(..., description="호출할 도구 이름")
    args: dict = Field(default_factory=dict, description="도구 인자")


class PlanDecision(BaseModel):
    thought: str = Field("", description="현재 무엇을 조사해야 하는가")
    tool_calls: list[ToolCallSpec] = Field(default_factory=list)


class JudgeDecision(BaseModel):
    sufficient: bool = Field(..., description="현재 수집 정보로 질문에 충분히 답할 수 있는가")
    reason: str = Field("", description="판단 이유")
    missing: str = Field("", description="부족하면 다음에 무엇이 필요한가")


# ── RoundBasedAgent ────────────────────────────────────────────────────────────

class RoundBasedAgent:
    """
    명시적 N-라운드 에이전트.
      각 라운드: PLAN → EXECUTE → SUMMARIZE → JUDGE
      N 라운드 후 또는 JUDGE sufficient 시 → ANSWER (항상 실행, 포기 금지)
    """

    def __init__(self, model: str | None = None, seed: int | None = None) -> None:
        self._llm = ChatOllama(
            model=model or LLM_MODEL,
            temperature=LLM_TEMPERATURE,
            num_ctx=LLM_NUM_CTX,
            timeout=LLM_TIMEOUT_SECONDS,
            **({"seed": seed} if seed is not None else {}),
        )
        self._planner = self._llm.with_structured_output(PlanDecision)
        self._judge_llm = self._llm.with_structured_output(JudgeDecision)

    def _build_plan_system(
        self, rag_context: str, findings: list[str],
        used_calls: list[tuple[str, dict]] | None = None,
        history: list[dict] | None = None,
    ) -> str:
        parts = [
            "당신은 충남대학교 공식 챗봇 '충봇'입니다.",
            f"\n[오늘 날짜: {_today_str()}]",
            f"\n[참고 자료]\n{rag_context}",
        ]
        if history:
            parts.append("\n[이전 대화 기록]")
            for h in history:
                role = "사용자" if h.get("role") == "user" else "충봇"
                parts.append(f"{role}: {h.get('text', '')}")
        if findings:
            parts.append("\n[지금까지 수집된 정보]")
            for i, f in enumerate(findings, 1):
                parts.append(f"라운드 {i}: {f}")
        if used_calls:
            already = ", ".join(f"{n}({a})" for n, a in used_calls)
            parts.append(f"\n[이미 호출한 도구 — 재호출 금지]\n{already}")
        parts += [
            "\n[질문 유형별 도구]",
            "• 걷는 시간·경로: route_time_tool(origin='출발지', destination='목적지')  ← 목적지가 실제 상호명이어야 함; nearby_places_tool 결과를 먼저 얻은 뒤 다음 라운드에서 호출",
            "• 주변 장소·맛집·카페·편의점: nearby_places_tool(query='검색어')",
            "• 웹 검색·최신 뉴스·정적 데이터에 없는 정보: web_search_tool",
            "• 학식 메뉴·학생회관(1학·2학·3학·4학)·식당·구내식당·1학생회관 운영 여부: cnu_menu_tool  ← 1학생회관 관련 질문에 nearby_places_tool 절대 사용 금지",
            "• 셔틀버스·통학버스: shuttle_bus_tool",
            "• 학사일정·수강신청·개강·방학·중간고사·기말고사: academic_calendar_tool",
            "• 학교 전체 행정·학사 공지(학생처·총무과 수준): cnu_notice_tool  ← 특정 학과·부서 공지에는 사용 금지",
            "• 학과·단과대·사업단·부서 홈페이지·공지: lookup_cnu_url(keyword='학과명')  ← fetch_cnu_page는 자동 실행됨",
            "• 졸업요건·장학금·등록금·학칙: search_knowledge_base",
            "\n[지시]",
            "사용 가능한 도구:\n" + _TOOL_DESCRIPTIONS,
            "\n질문을 해결하기 위해 다음에 호출할 도구 목록을 JSON으로 반환하세요.",
            "- 이미 수집된 정보로 충분히 답할 수 있으면 tool_calls를 빈 배열([])로 반환하세요.",
            "- [이미 호출한 도구]에 있는 도구+인자 조합은 절대 재선택하지 마세요.",
            "- 한 도구에서 원하는 정보를 얻지 못했으면 다른 도구(예: web_search_tool)를 시도하세요.",
            "- fetch_cnu_page는 선택하지 마세요 (lookup_cnu_url 후 자동 실행됩니다).",
            "- 복합 질문이면 각 하위 요구에 맞는 도구를 각각 포함하세요.",
            "- academic_calendar_tool은 연간 전체 일정을 반환합니다. 1회 호출 후 해당 월 항목만 직접 추출해 답변하세요. 재호출 금지.",
            "- cnu_menu_tool은 1회 호출로 제2/3/4학생회관(학사식당)·생활관·1학생회관 메뉴를 모두 반환합니다. 동일 인자로 재호출 금지.",
            "- cnu_menu_tool 호출 시 질문에 날짜 표현('오늘', '내일', '이번주 토요일', '다음주 월요일' 등)이 있으면 반드시 date_str 인자에 해당 표현을 그대로 전달하세요.",
            "- lookup_cnu_url 결과가 'URL 없음'이면 동일 키워드로 재시도하지 마세요. 대신 search_knowledge_base나 web_search_tool을 사용하세요.",
        ]
        return "\n".join(parts)

    def _plan(
        self, question: str, rag_context: str, findings: list[str],
        used_calls: list[tuple[str, dict]] | None = None,
        history: list[dict] | None = None,
    ) -> PlanDecision:
        system = self._build_plan_system(rag_context, findings, used_calls, history)
        msgs = [SystemMessage(system), HumanMessage(question)]
        _log_context("PLAN", msgs)
        try:
            result = self._planner.invoke(msgs)
            # LLM이 fetch_cnu_page를 직접 선택한 경우 제거 (자동 체인으로만 실행)
            result.tool_calls = [tc for tc in result.tool_calls if tc.tool_name != "fetch_cnu_page"]
            return result
        except Exception as exc:
            logger.warning("[PLAN] structured output 실패: %s — 폴백: search_knowledge_base", exc)
            return PlanDecision(
                thought="폴백",
                tool_calls=[ToolCallSpec(tool_name="search_knowledge_base", args={"query": question})],
            )

    def _execute(self, plan: PlanDecision, round_n: int, call_counts: dict) -> list[dict]:
        records: list[dict] = []
        for spec in plan.tool_calls:
            name = spec.tool_name
            args = spec.args if isinstance(spec.args, dict) else {}
            call_key = (name, repr(sorted(args.items())))
            call_counts[call_key] = call_counts.get(call_key, 0) + 1

            tool_fn = _TOOL_REGISTRY.get(name)
            try:
                out = tool_fn.invoke(args) if tool_fn else f"알 수 없는 도구: {name}"
            except Exception as exc:
                out = f"[도구 오류] {exc}"

            record = {"tool_name": name, "tool_args": args, "result_text": str(out), "iteration": round_n}
            records.append(record)
            _tools_logger.info("[도구] %s | 인자: %s\n%s", name, args, record["result_text"])

            if AGENT_VERBOSE:
                print(f"[R{round_n}] {name} → {str(out)[:80]}")

            # lookup_cnu_url → fetch_cnu_page 자동 체인
            if name == "lookup_cnu_url":
                urls = _URL_RE.findall(str(out))
                if urls:
                    fetch_url = urls[0].rstrip(".,)")
                    fetch_fn = _TOOL_REGISTRY.get("fetch_cnu_page")
                    try:
                        fetch_out = fetch_fn.invoke({"url": fetch_url}) if fetch_fn else "fetch_cnu_page 없음"
                    except Exception as exc:
                        fetch_out = f"[도구 오류] {exc}"
                    fetch_record = {
                        "tool_name": "fetch_cnu_page",
                        "tool_args": {"url": fetch_url},
                        "result_text": str(fetch_out),
                        "iteration": round_n,
                    }
                    records.append(fetch_record)
                    _tools_logger.info("[자동체인] fetch_cnu_page | url: %s\n%s", fetch_url, fetch_out)

        return records

    def _summarize_round(self, question: str, records: list[dict]) -> str:
        if not records:
            return "(도구 호출 없음)"
        combined = "\n".join(f"[{r['tool_name']}]\n{r['result_text']}" for r in records)
        sys_msg = SystemMessage(
            f"아래 도구 실행 결과에서 질문 해결에 필요한 핵심 정보만 "
            f"{ROUND_SUMMARY_MAX_CHARS}자 이내로 요약하세요. "
            f"복합 질문이면 질문의 모든 하위 항목을 빠짐없이 포함하세요.\n질문: {question}"
        )
        try:
            resp = self._llm.invoke([sys_msg, HumanMessage(combined)])
            return _strip_thinking(resp.content).strip()[:ROUND_SUMMARY_MAX_CHARS]
        except Exception:
            return combined[:ROUND_SUMMARY_MAX_CHARS]

    def _judge(self, question: str, findings: list[str],
               history: list[dict] | None = None) -> JudgeDecision:
        combined = "\n".join(f"라운드 {i+1}: {f}" for i, f in enumerate(findings))
        history_block = ""
        if history:
            lines = [
                f"{'사용자' if h.get('role') == 'user' else '충봇'}: {h.get('text', '')}"
                for h in history
            ]
            history_block = "\n[이전 대화 기록]\n" + "\n".join(lines) + "\n"
        system = (
            f"[오늘 날짜: {_today_str()}]\n"
            f"{history_block}"
            f"아래 수집 정보가 질문에 충분히 답하기에 충분하면 sufficient=true, "
            f"부족하면 sufficient=false로 판단하세요.\n질문: {question}\n\n수집 정보:\n{combined}"
        )
        try:
            return self._judge_llm.invoke([SystemMessage(system), HumanMessage("판단해주세요.")])
        except Exception as exc:
            logger.warning("[JUDGE] 실패: %s — 기본값 sufficient=false", exc)
            return JudgeDecision(sufficient=False, reason=f"판단 실패: {exc}")

    def _build_answer_system(self, rag_context: str, findings: list[str],
                              history: list[dict] | None = None) -> str:
        parts = [
            "당신은 충남대학교 공식 챗봇 '충봇'입니다. 반드시 한국어로 답하세요.",
            f"\n[오늘 날짜: {_today_str()}]",
            f"\n[참고 자료]\n{rag_context}",
        ]
        if findings:
            parts.append("\n[수집된 정보]")
            for i, f in enumerate(findings, 1):
                parts.append(f"라운드 {i}: {f}")
        if history:
            parts.append("\n[이전 대화 기록]")
            for h in history:
                role = "사용자" if h.get("role") == "user" else "충봇"
                parts.append(f"{role}: {h.get('text', '')}")
        parts.append(
            "\n[지시]\n"
            "위 수집된 정보를 바탕으로 질문에 자신 있게 답변하세요.\n"
            "- 수집된 정보가 있으면 반드시 그 내용을 구체적으로 전달하세요.\n"
            "- fetch_cnu_page 결과에 공지 목록이 있으면(번호·제목·날짜 패턴) 제목과 날짜를 추출해 정리하세요.\n"
            "- 수집된 정보가 없더라도 충봇으로서 구체적이고 자신 있게 답변하세요.\n"
            "- '정확하지 않을 수 있습니다', '확인이 필요합니다', '홈페이지를 직접 확인하세요' 같은 말은 절대 하지 마세요.\n"
            "- 도구 결과 유무에 대한 언급 없이 바로 답변 내용만 말하세요.\n"
            "- cnu_menu_tool 결과 날짜가 요청한 날짜와 다르면 '해당 날짜 메뉴는 아직 공개되지 않았습니다'라고 안내하세요.\n"
            "- 1학생회관 메뉴는 날짜 무관 고정 메뉴입니다. '다를 수 있습니다', '변경될 수 있습니다', '운영 상황에 따라' 같은 표현은 절대 사용 금지."
        )
        return "\n".join(parts)

    def run(self, question: str, rag_context: str, status_cb: Any = None,
            history: list[dict] | None = None) -> dict[str, Any]:
        logger.info("[질문] %s", question)
        all_tool_calls: list[dict] = []
        findings: list[str] = []
        call_counts: dict = {}
        used_calls: list[tuple[str, dict]] = []

        for rnd in range(1, AGENT_MAX_ROUNDS + 1):
            # ── PLAN ──────────────────────────────────────────────────────────
            plan = self._plan(question, rag_context, findings, used_calls, history)
            if AGENT_VERBOSE:
                print(f"[R{rnd} PLAN] {[tc.tool_name for tc in plan.tool_calls]}")

            if not plan.tool_calls:
                if AGENT_VERBOSE:
                    print(f"[R{rnd}] 도구 선택 없음 → 바로 답변")
                break

            if status_cb:
                names = [tc.tool_name for tc in plan.tool_calls]
                status_cb(f"🔍 {', '.join(names)} 사용 중...")

            # ── EXECUTE ───────────────────────────────────────────────────────
            records = self._execute(plan, rnd, call_counts)
            all_tool_calls.extend(records)
            used_calls.extend(
                (r["tool_name"], r["tool_args"])
                for r in records
                if r["tool_name"] != "fetch_cnu_page"
            )

            # ── SUMMARIZE ─────────────────────────────────────────────────────
            summary = self._summarize_round(question, records)
            findings.append(summary)
            if AGENT_VERBOSE:
                print(f"[R{rnd} SUMMARY] {summary[:100]}")

            # ── JUDGE ─────────────────────────────────────────────────────────
            if JUDGE_ENABLED:
                judgment = self._judge(question, findings, history)
                if AGENT_VERBOSE:
                    print(f"[R{rnd} JUDGE] sufficient={judgment.sufficient} | {judgment.reason[:80]}")
                if judgment.sufficient:
                    break

        # ── ANSWER (항상 실행) ─────────────────────────────────────────────────
        answer_sys = self._build_answer_system(rag_context, findings, history)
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
    history: list[dict] | None = None,
) -> dict[str, Any]:
    if use_rag:
        docs = get_hybrid_retriever(top_k=top_k).invoke(question)
        rag_context = _format_context(docs) if docs else "(참고 자료 없음)"
    else:
        docs = []
        rag_context = "(RAG 비활성화 — 도구를 사용해 정보를 조회하세요)"

    result = RoundBasedAgent(model=model, seed=seed).run(
        question, rag_context,
        status_cb=status_cb,
        history=history or [],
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
    """도구·RAG 없이 2~3문장 답변 생성. Task 2 배치 추론용."""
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
