# 평가 라운드 2 — 2026-06-08

## 1. 이번 라운드 변경
*(직접 기입 — 라운드 실행 후 개선 내용 추가)*

| # | 카테고리 | 변경 내용 | 파일 | 개선 차원 |
|---|---------|----------|------|---------|
| 1 | | | | |

## 2. 점수 요약

| 차원 | 이번 | 이전 | 델타 |
|------|------|------|------|
| accuracy | 0.0 | — | +0.0 |
| completeness | 0.0 | — | +0.0 |
| grounding | 0.0 | — | +0.0 |
| helpfulness | 0.0 | — | +0.0 |
| overall | 0.0 | — | +0.0 |

| 지표 | 이번 | 이전 | 델타 |
|------|------|------|------|
| 헤징(자신감 부족) | 0 | 1 | -1.0 |
| 중복 호출 | 3 | 2 | +1.0 |
| 빈 답변 | 0 | — | +0.0 |
| 평균 응답(s) | 118.2 | 32.9 | +85.3 |

## 3. 쿼리별 결과

| ID | 유형 | 호출 도구 | 헤징 | 중복 | 기대도구 일치 | 회귀 | 판정 |
|----|------|----------|------|------|------------|------|------|
| EQ01 | 단일 | cnu_menu_tool | — | 0 | ✅ |  | ✅ |
| EQ02 | 단일 | cnu_menu_tool, cnu_notice_tool | — | 0 | ✅ |  | ✅ |
| EQ03 | 단일 | academic_calendar_tool | — | 0 | ✅ |  | ✅ |
| EQ04 | 단일 | academic_calendar_tool, academic_calendar_tool, academic_calendar_tool | — | 2 | ✅ |  | ⚠️ |
| EQ05 | 단일 | route_time_tool | — | 0 | ✅ |  | ✅ |
| EQ06 | 단일 | nearby_places_tool, nearby_places_tool, web_search_tool | — | 0 | ✅ |  | ✅ |
| EQ07 | 단일 | shuttle_bus_tool | — | 0 | ✅ |  | ✅ |
| EQ08 | 체인 | lookup_cnu_url, search_knowledge_base, search_knowledge_base, search_knowledge_base | — | 0 | — |  | ✅ |
| EQ09 | 체인 | lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ |  | ✅ |
| EQ10 | 체인 | nearby_places_tool | — | 0 | — |  | ✅ |
| EQ11 | 체인 | cnu_menu_tool, route_time_tool | — | 0 | ✅ |  | ✅ |
| EQ12 | 체인 | search_knowledge_base, search_knowledge_base | — | 0 | — |  | ✅ |
| EQ13 | 복합 | cnu_notice_tool, web_search_tool, search_knowledge_base, lookup_cnu_url, search_knowledge_base, lookup_cnu_url | — | 1 | ✅ |  | ⚠️ |
| EQ14 | 복합 | cnu_menu_tool, academic_calendar_tool, shuttle_bus_tool | — | 0 | ✅ |  | ✅ |
| EQ15 | 복합 | cnu_notice_tool, search_knowledge_base | — | 0 | ✅ |  | ✅ |

## 4. 회귀 분석

신규 회귀 없음.

## 5. 근본 원인 분석 (Claude 직접 기입)

*(이 섹션은 실행 후 Claude가 직접 분석 내용을 기입합니다.)*


## 6. 다음 라운드 후보

*(분석 후 개선 후보를 선정해 기입. 회귀 해소 최우선.)*

- [ ] (후보 1)
- [ ] (후보 2)
- [ ] (후보 3)

## 7. judge_error / empty_answer / 이상 케이스

없음.
