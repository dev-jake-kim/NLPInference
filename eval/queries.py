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
        "query": "정문에서 중앙도서관까지 걸어서 얼마나 걸려?",
        "expected_tools": ["route_time_tool"],
        "answerable": True,
    },
    {
        "id": "EQ02",
        "type": "single",
        "query": "오늘 점심 메뉴 알려줘",
        "expected_tools": ["cnu_menu_tool"],
        "answerable": True,
    },
    {
        "id": "EQ03",
        "type": "single",
        "query": "충남대 최신 뉴스 검색해줘",
        "expected_tools": ["web_search_tool"],
        "answerable": True,
    },
    {
        "id": "EQ04",
        "type": "single",
        "query": "생활관에서 공학대학까지 걸어서 몇 분 걸려?",
        "expected_tools": ["route_time_tool"],
        "answerable": True,
    },
    {
        "id": "EQ05",
        "type": "single",
        "query": "충남대 기숙사(생활관) 입주 신청 방법 알려줘",
        "expected_tools": ["search_knowledge_base"],
        "answerable": True,
    },
    # ── chain (7개) ──────────────────────────────────────────────────────────
    {
        "id": "EQ06",
        "type": "chain",
        "query": "컴퓨터인공지능학부 최신 공지사항 3개 제목 알려줘",
        "expected_tools": ["lookup_cnu_url", "fetch_cnu_page"],
        "answerable": True,
    },
    {
        "id": "EQ07",
        "type": "chain",
        "query": "경영학부 홈페이지에서 교학팀 연락처 찾아줘",
        "expected_tools": ["lookup_cnu_url", "fetch_cnu_page"],
        "answerable": False,  # 홈페이지에 연락처 직접 노출 안 될 수 있음
    },
    {
        "id": "EQ08",
        "type": "chain",
        "query": "소프트웨어중심대학사업단 최신 공지사항 알려줘",
        "expected_tools": ["lookup_cnu_url", "search_knowledge_base"],
        "answerable": False,  # urls.py 미등재 → search_knowledge_base fallback 기대
    },
    {
        "id": "EQ09",
        "type": "chain",
        "query": "자연대 근처 카페 추천해줘. 그리고 거기서 중앙도서관까지 얼마나 걸려?",
        "expected_tools": ["nearby_places_tool", "route_time_tool"],
        "answerable": True,
    },
    {
        "id": "EQ10",
        "type": "chain",
        "query": "인문대학 최신 공지사항 2개만 알려줘",
        "expected_tools": ["lookup_cnu_url", "fetch_cnu_page"],
        "answerable": True,
    },
    {
        "id": "EQ11",
        "type": "chain",
        "query": "중앙도서관 근처 편의점 알려주고, 거기서 정문까지 걸어서 얼마나 걸리는지도 알려줘",
        "expected_tools": ["nearby_places_tool", "route_time_tool"],
        "answerable": True,
    },
    {
        "id": "EQ12",
        "type": "chain",
        "query": "취업지원본부 홈페이지 주소랑 최신 공지 알려줘",
        "expected_tools": ["lookup_cnu_url", "fetch_cnu_page"],
        "answerable": False,  # urls.py 미등재 가능성
    },
    # ── composite (3개) ──────────────────────────────────────────────────────
    {
        "id": "EQ13",
        "type": "composite",
        "query": "오늘 저녁 식단이랑 정문 근처 맛집도 같이 알려줘",
        "expected_tools": ["cnu_menu_tool", "nearby_places_tool"],
        "answerable": True,
    },
    {
        "id": "EQ14",
        "type": "composite",
        "query": "공대에서 농대까지 걸어서 몇 분 걸려? 그리고 농대 근처 편의점도 알려줘",
        "expected_tools": ["route_time_tool", "nearby_places_tool"],
        "answerable": True,
    },
    {
        "id": "EQ15",
        "type": "composite",
        "query": "충남대 최신 취업 관련 뉴스 검색하고, 컴퓨터인공지능학부 공지사항도 알려줘",
        "expected_tools": ["web_search_tool", "lookup_cnu_url", "fetch_cnu_page"],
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
