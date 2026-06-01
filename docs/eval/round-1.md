# 평가 라운드 1 — 2026-06-01

## 1. 이번 라운드 변경
*(직접 기입 — 라운드 실행 후 개선 내용 추가)*

| # | 카테고리 | 변경 내용 | 파일 | 개선 차원 |
|---|---------|----------|------|---------|
| 1 | | | | |

## 2. 점수 요약

| 차원 | 이번 | 이전 | 델타 |
|------|------|------|------|
| accuracy | 3.67 | 3.57 | +0.1 |
| completeness | 4.33 | 3.57 | +0.76 |
| grounding | 4.0 | 3.86 | +0.14 |
| helpfulness | 4.0 | 3.71 | +0.29 |
| overall | 4.0 | 3.71 | +0.29 |

| 지표 | 이번 | 이전 | 델타 |
|------|------|------|------|
| 도구 통과율(%) | 73 | 80 | -7.0 |
| 중복 호출 | 0 | — | +0.0 |
| 빈 답변 | 0 | — | +0.0 |
| judge_error | 9 | 8 | +1.0 |
| 평균 응답(s) | 20.6 | 23.8 | -3.2 |

## 3. 쿼리별 결과

| ID | 유형 | answerable | 호출 도구 | 도구판정 | judge | 중복 | 회귀 | 판정 |
|----|------|-----------|----------|---------|-------|------|------|------|
| EQ01 | 단일 | ✅ | route_time_tool | ✅ | ERR | 0 |  | ⚠️ |
| EQ02 | 단일 | ✅ | cnu_menu_tool | ✅ | 5 | 0 |  | ✅ |
| EQ03 | 단일 | ✅ | web_search_tool | ✅ | ERR | 0 |  | ⚠️ |
| EQ04 | 단일 | ✅ | route_time_tool | ✅ | 5 | 0 |  | ✅ |
| EQ05 | 단일 | ✅ | lookup_cnu_url, lookup_cnu_url, lookup_cnu_url, web_search_tool | ❌ 미호출: ['search_knowledge_base'] | ERR | 0 | 🔴 회귀 | ❌ |
| EQ06 | 체인 | ✅ | lookup_cnu_url, fetch_cnu_page | ✅ | 4 | 0 |  | ✅ |
| EQ07 | 체인 | ❌ | lookup_cnu_url, fetch_cnu_page, lookup_cnu_url, search_knowledge_base | ✅ | ERR | 0 |  | ⚠️ |
| EQ08 | 체인 | ❌ | lookup_cnu_url, fetch_cnu_page | ❌ 미호출: ['search_knowledge_base'] | 1 | 0 | 🔴 회귀 | ❌ |
| EQ09 | 체인 | ✅ | nearby_places_tool | ❌ 미호출: ['route_time_tool'] | ERR | 0 |  | ❌ |
| EQ10 | 체인 | ✅ | lookup_cnu_url, fetch_cnu_page | ✅ | ERR | 0 |  | ⚠️ |
| EQ11 | 체인 | ✅ | nearby_places_tool | ❌ 미호출: ['route_time_tool'] | 4 | 0 |  | ❌ |
| EQ12 | 체인 | ❌ | lookup_cnu_url, fetch_cnu_page | ✅ | ERR | 0 |  | ⚠️ |
| EQ13 | 복합 | ✅ | cnu_menu_tool, nearby_places_tool | ✅ | ERR | 0 |  | ⚠️ |
| EQ14 | 복합 | ✅ | route_time_tool, nearby_places_tool | ✅ | 5 | 0 |  | ✅ |
| EQ15 | 복합 | ✅ | web_search_tool, lookup_cnu_url, fetch_cnu_page, fetch_cnu_page | ✅ | ERR | 0 |  | ⚠️ |

## 4. 회귀 분석

- **EQ05**: 충남대 기숙사(생활관) 입주 신청 방법 알려줘  →  미호출: 미호출: ['search_knowledge_base']
- **EQ08**: 소프트웨어중심대학사업단 최신 공지사항 알려줘  →  미호출: 미호출: ['search_knowledge_base']

## 5. 근본 원인 분석 (Claude 직접 기입)

*(이 섹션은 실행 후 Claude가 직접 분석 내용을 기입합니다.)*


## 6. 다음 라운드 후보

*(분석 후 개선 후보를 선정해 기입. 회귀 해소 최우선.)*

- [ ] (후보 1)
- [ ] (후보 2)
- [ ] (후보 3)

## 7. judge_error / empty_answer / 이상 케이스

- judge_error: **EQ01** — judge 호출/파싱 2회 실패
- judge_error: **EQ03** — judge 호출/파싱 2회 실패
- judge_error: **EQ05** — judge 호출/파싱 2회 실패
- judge_error: **EQ07** — judge 호출/파싱 2회 실패
- judge_error: **EQ09** — judge 호출/파싱 2회 실패
- judge_error: **EQ10** — judge 호출/파싱 2회 실패
- judge_error: **EQ12** — judge 호출/파싱 2회 실패
- judge_error: **EQ13** — judge 호출/파싱 2회 실패
- judge_error: **EQ15** — judge 호출/파싱 2회 실패
