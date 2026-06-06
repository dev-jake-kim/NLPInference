"""테스트 쿼리셋 정의.

각 쿼리:
  id            — 식별자 (EQ01~EQ15)
  type          — single | chain | composite
  query         — 질문 텍스트
  expected_tools — 기대 도구 목록 (EXPECTED_TOOLS 역할)
  answerable    — 현재 데이터로 완전한 답변이 가능한지 여부
                  False: 데이터 부재로 "확인 불가"가 올바른 답
"""
from __future__ import annotations

from typing import TypedDict


class Query(TypedDict):
    id: str
    type: str          # single | chain | composite
    query: str
    expected_tools: list[str]
    answerable: bool


QUERIES: list[Query] = [
    # ── single (5개) ────────────────────────────────────────────────────────
    {
        "id": "EQ01",
        "type": "single",
        "query": "충남대에서 F학점 받으면 성적 처리가 어떻게 돼?",
        "expected_tools": ["search_knowledge_base"],
        "answerable": True,
    },
    {
        "id": "EQ02",
        "type": "single",
        "query": "오늘 2학에서 뭐 나와?",
        "expected_tools": ["cnu_menu_tool"],
        "answerable": True,
    },
    {
        "id": "EQ03",
        "type": "single",
        "query": "이번 학기 기말시험 기간이 언제야?",
        "expected_tools": ["academic_calendar_tool"],
        "answerable": True,
    },
    {
        "id": "EQ04",
        "type": "single",
        "query": "공대 3호관에서 가장 가까운 버스 정류장이 어디야?",
        "expected_tools": ["nearby_places_tool"],
        "answerable": True,
    },
    {
        "id": "EQ05",
        "type": "single",
        "query": "충남대 장학금 관련 최신 공지 알려줘",
        "expected_tools": ["cnu_notice_tool"],
        "answerable": True,
    },
    # ── chain (7개) ──────────────────────────────────────────────────────────
    {
        "id": "EQ06",
        "type": "chain",
        "query": "경상대학 최신 공지사항 알려줘",
        "expected_tools": ["lookup_cnu_url", "fetch_cnu_page"],
        "answerable": True,
    },
    {
        "id": "EQ07",
        "type": "single",
        "query": "휴대전화를 잃어버렸는데 학교에 분실물 센터가 있을까?",
        "expected_tools": ["search_knowledge_base"],
        "answerable": False,  # KB에 분실물 센터 정보 미등재 예상
    },
    {
        "id": "EQ08",
        "type": "single",
        "query": "충남대 반도체 연구 관련 최신 뉴스 검색해줘",
        "expected_tools": ["web_search_tool"],
        "answerable": True,
    },
    {
        "id": "EQ09",
        "type": "chain",
        "query": "도서관 근처 카페 알려줘. 거기서 학생회관까지 걸어서 얼마나 걸려?",
        "expected_tools": ["nearby_places_tool", "route_time_tool"],
        "answerable": True,
    },
    {
        "id": "EQ10",
        "type": "chain",
        "query": "전자공학과 최신 공지사항 알려줘",
        "expected_tools": ["lookup_cnu_url", "fetch_cnu_page"],
        "answerable": True,
    },
    {
        "id": "EQ11",
        "type": "chain",
        "query": "충남대 정문 앞 맛집 알려줘. 거기서 공대 건물까지 걸어서 얼마나 걸려?",
        "expected_tools": ["nearby_places_tool", "route_time_tool"],
        "answerable": True,
    },
    {
        "id": "EQ12",
        "type": "single",
        "query": "학교 정문에서 유성구청까지 이동 시간 알려줘",
        "expected_tools": ["route_time_tool"],
        "answerable": True,
    },
    # ── composite (3개) ──────────────────────────────────────────────────────
    {
        "id": "EQ13",
        "type": "composite",
        "query": "이번 학기 종강일 알려줘. 그리고 충남대 졸업 이수학점 요건도 설명해줘",
        "expected_tools": ["academic_calendar_tool", "search_knowledge_base"],
        "answerable": True,
    },
    {
        "id": "EQ14",
        "type": "composite",
        "query": "오늘 점심 학식 메뉴 알려줘. 그리고 충남대 국제교류 관련 최신 뉴스도 검색해줘",
        "expected_tools": ["cnu_menu_tool", "web_search_tool"],
        "answerable": True,
    },
    {
        "id": "EQ15",
        "type": "composite",
        "query": "충남대 생활관 관련 공지사항 알려주고, 셔틀버스 운행 정보도 같이 알려줘",
        "expected_tools": ["cnu_notice_tool", "shuttle_bus_tool"],
        "answerable": True,
    },
]

# 도구별 기대 커버리지 확인 (최소 2개 쿼리)
if __name__ == "__main__":
    from collections import Counter
    tool_count: Counter = Counter()
    for q in QUERIES:
        for t in q["expected_tools"]:
            tool_count[t] += 1
    print("Tool coverage:")
    for tool, count in sorted(tool_count.items()):
        status = "✅" if count >= 2 else "❌"
        print(f"  {status} {tool}: {count}")
    types = Counter(q["type"] for q in QUERIES)
    print(f"\nType distribution: {dict(types)}")
    answerable = sum(1 for q in QUERIES if q["answerable"])
    print(f"Answerable: {answerable}/{len(QUERIES)}")
