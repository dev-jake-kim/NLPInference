"""테스트 쿼리셋 정의.

각 쿼리:
  id            — 식별자 (EQ01~EQ15)
  type          — single | chain | composite
  query         — 질문 텍스트 (네이버 지식인 실제 질문 패턴 기반)
  expected_tools — 기대 도구 목록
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
    # ── 1학생회관 — 기본 조회 ────────────────────────────────────────────────
    {
        "id": "EQ01",
        "type": "single",
        "query": "오늘 1학생회관 메뉴랑 가격 알려줘",
        "expected_tools": ["cnu_menu_tool"],
        "answerable": True,
        # 검사 포인트: 1학생회관 섹션별 메뉴+가격 포함 여부
    },
    {
        "id": "EQ02",
        "type": "single",
        "query": "이번주 토요일에 1학생회관에서 밥 먹을 수 있어?",
        "expected_tools": ["cnu_menu_tool"],
        "answerable": True,
        # 검사 포인트: 주말 → 휴무 안내
    },
    {
        "id": "EQ03",
        "type": "single",
        "query": "1학생회관에서 5000원 이하로 먹을 수 있는 메뉴 뭐 있어?",
        "expected_tools": ["cnu_menu_tool"],
        "answerable": True,
        # 검사 포인트: 가격 기반 필터링 추론
    },
    {
        "id": "EQ04",
        "type": "single",
        "query": "1학생회관 돈까스 메뉴 가격이 얼마야?",
        "expected_tools": ["cnu_menu_tool"],
        "answerable": True,
        # 검사 포인트: 양식 섹션에서 돈까스 종류+가격 추출
    },
    # ── 학사식당/생활관 — 가격 포함 여부 ──────────────────────────────────────
    {
        "id": "EQ05",
        "type": "single",
        "query": "오늘 학생식당 점심 메뉴 가격이랑 같이 알려줘",
        "expected_tools": ["cnu_menu_tool"],
        "answerable": True,
        # 검사 포인트: mobileadmin API 응답에 가격 포함 여부
    },
    {
        "id": "EQ06",
        "type": "single",
        "query": "오늘 생활관 저녁 식단이랑 가격 알려줘",
        "expected_tools": ["cnu_menu_tool"],
        "answerable": False,
        # 검사 포인트: dorm API는 가격 정보 미제공 → "가격 확인 불가" 안내가 올바른 답
    },
    # ── 복합 — 식당 비교 ─────────────────────────────────────────────────────
    {
        "id": "EQ07",
        "type": "composite",
        "query": "오늘 1학생회관이랑 학생식당 점심 메뉴 둘 다 알려줘. 가격도 포함해서",
        "expected_tools": ["cnu_menu_tool"],
        "answerable": True,
        # 검사 포인트: 1학생회관(가격 있음) + 학사식당(가격 있는지) 통합 비교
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
