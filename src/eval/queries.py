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
    # ── single — 시간 키워드 ─────────────────────────────────────────────────
    {
        "id": "EQ01",
        "type": "single",
        "query": "어제 학생식당 점심 메뉴 뭐 나왔어?",
        "expected_tools": ["cnu_menu_tool"],
        "answerable": True,
        # 검사 포인트: '어제' → date_str에 어제 날짜 전달
    },
    {
        "id": "EQ02",
        "type": "single",
        "query": "다음주 화요일 점심 학식 알려줘",
        "expected_tools": ["cnu_menu_tool"],
        "answerable": True,
        # 검사 포인트: '다음주' → +7일 날짜 변환
    },
    {
        "id": "EQ03",
        "type": "single",
        "query": "이번 학기 기말고사 기간 언제야?",
        "expected_tools": ["academic_calendar_tool"],
        "answerable": True,
    },
    {
        "id": "EQ04",
        "type": "single",
        "query": "다음달에 학사 일정 뭐 있어?",
        "expected_tools": ["academic_calendar_tool"],
        "answerable": True,
        # 검사 포인트: '다음달' 키워드를 학사일정 조회로 연결
    },
    # ── single — 장소 키워드 ─────────────────────────────────────────────────
    {
        "id": "EQ05",
        "type": "single",
        "query": "정문에서 공과대학까지 걸어서 얼마나 걸려?",
        "expected_tools": ["route_time_tool"],
        "answerable": True,
        # 검사 포인트: '정문', '공과대학' CAMPUS_COORDS 직접 resolve
    },
    {
        "id": "EQ06",
        "type": "single",
        "query": "서문 근처 편의점 어디 있어?",
        "expected_tools": ["nearby_places_tool"],
        "answerable": True,
        # 검사 포인트: '서문' alias resolve → Kakao 로컬 검색
    },
    {
        "id": "EQ07",
        "type": "single",
        "query": "오늘 충남대 순환버스 첫차 몇 시야?",
        "expected_tools": ["shuttle_bus_tool"],
        "answerable": True,
        # 검사 포인트: '오늘' 시간 키워드 + 버스 도구 연결
    },
    # ── chain — 순차 의존 ────────────────────────────────────────────────────
    {
        "id": "EQ08",
        "type": "chain",
        "query": "컴퓨터융합학부 최신 공지사항 알려줘",
        "expected_tools": ["lookup_cnu_url", "fetch_cnu_page"],
        "answerable": True,
        # 검사 포인트: URL 조회 → 페이지 크롤링 순차 실행
    },
    {
        "id": "EQ09",
        "type": "chain",
        "query": "경제학과 홈페이지 최신 공지 알려줘",
        "expected_tools": ["lookup_cnu_url", "fetch_cnu_page"],
        "answerable": True,
    },
    {
        "id": "EQ10",
        "type": "chain",
        "query": "정문 앞 카페 알려줘. 거기서 중앙도서관까지 걸어서 얼마나 걸려?",
        "expected_tools": ["nearby_places_tool", "route_time_tool"],
        "answerable": True,
        # 검사 포인트: '정문' resolve + 카페명 → 도서관 경로 계산
    },
    {
        "id": "EQ11",
        "type": "chain",
        "query": "오늘 생활관 저녁 식단이랑 생활관에서 공과대학까지 도보 시간 알려줘",
        "expected_tools": ["cnu_menu_tool", "route_time_tool"],
        "answerable": True,
        # 검사 포인트: '오늘' + 생활관을 식단·경로 두 도구에 연결
    },
    {
        "id": "EQ12",
        "type": "chain",
        "query": "충남대 2026년 등록금 관련 최신 소식이랑 충남대 장학금 신청 요건 알려줘",
        "expected_tools": ["web_search_tool", "search_knowledge_base"],
        "answerable": True,
        # 검사 포인트: 일반 웹 검색 + 지식베이스 동시 활용
    },
    # ── composite — 독립 하위 질문 병렬 처리 ────────────────────────────────
    {
        "id": "EQ13",
        "type": "composite",
        "query": "충남대 최신 장학금 공지사항 알려줘. 한국장학재단 국가장학금 신청 방법도 알려줘",
        "expected_tools": ["cnu_notice_tool", "web_search_tool"],
        "answerable": True,
        # 검사 포인트: 교내 공지 + 외부 웹 검색 병렬
    },
    {
        "id": "EQ14",
        "type": "composite",
        "query": "오늘 점심 학식이랑 이번 학기 수강정정 기간, 그리고 순환버스 첫차 시간도 알려줘",
        "expected_tools": ["cnu_menu_tool", "academic_calendar_tool", "shuttle_bus_tool"],
        "answerable": True,
        # 검사 포인트: '오늘' × 2 + 세 가지 독립 질문 병렬 처리 검증
    },
    {
        "id": "EQ15",
        "type": "composite",
        "query": "충남대 최신 공지 중 학사 관련 있어? 그리고 충남대 졸업 이수학점 요건도 알려줘",
        "expected_tools": ["cnu_notice_tool", "search_knowledge_base"],
        "answerable": True,
        # 검사 포인트: 공지사항 검색 + 지식베이스 병렬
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
