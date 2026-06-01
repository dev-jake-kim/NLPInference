# 평가 라운드 0 — 2026-06-01

## 1. 이번 라운드 변경
*(직접 기입 — 라운드 실행 후 개선 내용 추가)*

| # | 카테고리 | 변경 내용 | 파일 | 개선 차원 |
|---|---------|----------|------|---------|
| — | — | (Round 0 baseline, 변경 없음) | — | — |

## 2. 점수 요약

| 차원 | 이번 | 이전 | 델타 |
|------|------|------|------|
| accuracy | 3.57 | — | — |
| completeness | 3.57 | — | — |
| grounding | 3.86 | — | — |
| helpfulness | 3.71 | — | — |
| overall | 3.71 | — | — |

| 지표 | 이번 | 이전 | 델타 |
|------|------|------|------|
| 도구 통과율(%) | 80 | — | — |
| 중복 호출 | 0 | — | — |
| 빈 답변 | 0 | — | — |
| judge_error | 8 | — | — |
| 평균 응답(s) | 23.8 | — | — |

## 3. 쿼리별 결과

| ID | 유형 | answerable | 호출 도구 | 도구판정 | judge | 중복 | 회귀 | 판정 |
|----|------|-----------|----------|---------|-------|------|------|------|
| EQ01 | 단일 | ✅ | route_time_tool | ✅ | 5 | 0 |  | ✅ |
| EQ02 | 단일 | ✅ | cnu_menu_tool | ✅ | 5 | 0 |  | ✅ |
| EQ03 | 단일 | ✅ | web_search_tool | ✅ | ERR | 0 |  | ⚠️ |
| EQ04 | 단일 | ✅ | route_time_tool | ✅ | ERR | 0 |  | ⚠️ |
| EQ05 | 단일 | ✅ | search_knowledge_base, lookup_cnu_url, search_knowledge_base, search_knowledge_base | ✅ | 4 | 0 |  | ✅ |
| EQ06 | 체인 | ✅ | lookup_cnu_url, fetch_cnu_page | ✅ | 5 | 0 |  | ✅ |
| EQ07 | 체인 | ❌ | lookup_cnu_url, fetch_cnu_page, lookup_cnu_url, search_knowledge_base | ✅ | ERR | 0 |  | ⚠️ |
| EQ08 | 체인 | ❌ | lookup_cnu_url, search_knowledge_base, search_knowledge_base, search_knowledge_base | ✅ | 2 | 0 |  | ✅ |
| EQ09 | 체인 | ✅ | nearby_places_tool | ❌ 미호출: ['route_time_tool'] | ERR | 0 |  | ❌ |
| EQ10 | 체인 | ✅ | lookup_cnu_url, fetch_cnu_page | ✅ | ERR | 0 |  | ⚠️ |
| EQ11 | 체인 | ✅ | nearby_places_tool | ❌ 미호출: ['route_time_tool'] | ERR | 0 |  | ❌ |
| EQ12 | 체인 | ❌ | lookup_cnu_url, search_knowledge_base, search_knowledge_base, lookup_cnu_url | ❌ 미호출: ['fetch_cnu_page'] | 3 | 0 |  | ❌ |
| EQ13 | 복합 | ✅ | cnu_menu_tool, nearby_places_tool | ✅ | ERR | 0 |  | ⚠️ |
| EQ14 | 복합 | ✅ | route_time_tool, nearby_places_tool | ✅ | ERR | 0 |  | ⚠️ |
| EQ15 | 복합 | ✅ | web_search_tool, lookup_cnu_url, fetch_cnu_page | ✅ | 2 | 0 |  | ✅ |

## 4. 회귀 분석

신규 회귀 없음.

## 5. 근본 원인 분석

### EQ09, EQ11 — route_time_tool 미호출 (❌)
- 패턴: `nearby_places_tool` 결과로 카페/편의점 목록을 얻은 뒤, 에이전트가 route_time_tool 없이 이동 시간을 직접 생성해 답변 종료.
- "거기서 ~까지 얼마나 걸려?" 부분을 도구 결과 없이 지식 기반으로 처리 → TC05 회귀와 동일 패턴.
- 원인: 시스템 프롬프트에 "거리/이동시간은 반드시 route_time_tool로만" 규칙 부재.

### EQ12 — fetch_cnu_page 미호출 (❌)
- `취업지원본부`가 urls.py에 없음 → `lookup_cnu_url` 실패 → `search_knowledge_base` fallback × 2 → fetch 없이 답변.
- answerable:false이지만 expected_tools에 fetch_cnu_page가 있어서 ❌ 판정.
- 근본: P5 데이터 부재 (urls.py 미등재).

### EQ08, EQ15 — judge score 2/5
- **EQ08** (SW중심사업단, answerable:false): lookup 실패 후 search_knowledge_base 결과로 "모른다"가 아닌 부정확한 내용을 답변 → grounding 저하.
- **EQ15** (뉴스+공지 복합): 뉴스 검색은 잘 됐으나 컴공 공지 일부가 누락되거나 형식이 불명확 → completeness 저하.

### judge_error 8/15
- EXAONE-4.5-33B reasoning 모드에서 max_tokens=2000 내 완료되지 않는 경우 발생.
- 비결정론적 동작 — 동일 유형 쿼리(EQ01 ✅ vs EQ04 ERR, EQ06 ✅ vs EQ10 ERR)에서 성공/실패 혼재.
- 인프라 이슈로 분류, 다음 라운드에서 judge_error 케이스 재시도 로직 검토.

## 6. 다음 라운드 후보

- [x] **A2** — `chain.py::_build_system` rule 추가: "이동시간·거리 질문에는 route_time_tool을 반드시 호출" (EQ09, EQ11 수정)
- [x] **C2** — `urls.py` 취업지원본부 + SW중심사업단 URL 추가 (EQ12, EQ08 데이터 보완)
- [x] **A1** — `chain.py::_build_system` 복합 질문 자체점검 rule: "모든 하위 요구를 빠짐없이 답변에 포함" (EQ15 completeness 개선)

## 7. judge_error / empty_answer / 이상 케이스

- judge_error: **EQ03** — judge 호출/파싱 2회 실패
- judge_error: **EQ04** — judge 호출/파싱 2회 실패
- judge_error: **EQ07** — judge 호출/파싱 2회 실패
- judge_error: **EQ09** — judge 호출/파싱 2회 실패
- judge_error: **EQ10** — judge 호출/파싱 2회 실패
- judge_error: **EQ11** — judge 호출/파싱 2회 실패
- judge_error: **EQ13** — judge 호출/파싱 2회 실패
- judge_error: **EQ14** — judge 호출/파싱 2회 실패
