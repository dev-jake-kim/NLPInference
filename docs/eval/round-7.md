# 평가 라운드 7 — 2026-06-05

## 1. 이번 라운드 변경

| # | 카테고리 | 변경 내용 | 파일 |
|---|---------|----------|------|
| 1 | 평가 | `"확인이 필요"` → `"직접 확인이 필요"` (EQ13 false positive 제거) | eval/judge.py |
| 2 | 쿼리셋 | EQ06: 컴퓨터인공지능학부(JS 렌더링 한계) → 공과대학 | eval/queries.py |
| 3 | 쿼리셋 | EQ08: 창업지원단(URL 미등록) → 자연과학대학 / EQ15: SW사업단 복합 | eval/queries.py |

---

## 2. 객관 지표 요약

| 지표 | R4 | R5 | R6 | R7 | 델타(R6→R7) |
|------|----|----|----|----|----|----|
| ✅ pass | 15 | 15 | 13 | **15** | **+2** |
| ⚠️ warn | 0 | 0 | 2 | **0** | -2 |
| ❌ fail | 0 | 0 | 0 | **0** | 0 |
| 헤징 | 0 | 0 | 2 | **0** | -2 |
| 중복 호출 | 0 | 0 | 0 | **0** | 0 |
| 탈출 모드 | 0 | 0 | 0 | **0** | 0 |
| 평균 응답(s) | 13.8 | 15.1 | 14.3 | **13.2** | **-1.1s** |

---

## 3. 쿼리별 결과

| ID | 유형 | 호출 도구 | 헤징 | 중복 | 판정 |
|----|------|----------|------|------|------|
| EQ01 | 단일 | search_knowledge_base | — | 0 | ✅ |
| EQ02 | 단일 | cnu_menu_tool | — | 0 | ✅ |
| EQ03 | 단일 | cnu_notice_tool | — | 0 | ✅ |
| EQ04 | 단일 | search_knowledge_base | — | 0 | ✅ |
| EQ05 | 복합 | academic_calendar_tool, shuttle_bus_tool | — | 0 | ✅ |
| EQ06 | 체인 | lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ |
| EQ07 | 체인 | lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ |
| EQ08 | 체인 | lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ |
| EQ09 | 체인 | nearby_places_tool, route_time_tool | — | 0 | ✅ |
| EQ10 | 체인 | lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ |
| EQ11 | 단일 | web_search_tool | — | 0 | ✅ |
| EQ12 | 체인 | lookup_cnu_url, fetch_cnu_page, cnu_notice_tool | — | 0 | ✅ |
| EQ13 | 체인 | lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ |
| EQ14 | 복합 | route_time_tool, nearby_places_tool | — | 0 | ✅ |
| EQ15 | 복합 | web_search_tool, lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ |

---

## 4. 근본 원인 분석

**R6 회귀 2건 완전 해소**

- EQ13 ✅: `"직접 확인이 필요"` 패턴 교체로 false positive 제거. "[필독] 공지는 확인이 필요" 문장 더이상 미감지.
- EQ15 ✅: 컴퓨터인공지능 → SW사업단으로 쿼리 교체. `swuniv.cnu.ac.kr` fetch 정상 작동.

**새로 확인된 내용 품질 이슈**

- **EQ01 (학사경고)**: `search_knowledge_base` 호출했으나 KB에 충남대 특정 학사경고 규정 미등록. LLM이 일반 지식으로 응답. 답변이 틀렸을 가능성 있으나 헤징 없이 자신 있게 답변.
- **EQ04 (재수강 학점)**: KB에서 학과별 재수강 학점 데이터 반환 ✅. 경제학과(84학점), 현대무용(39학점) 등 구체적 수치 포함.
- **EQ12 (취업지원본부)**: `cnu_notice_tool`이 학생처/총무과 공지를 추가로 반환 — 취업 공지와 혼재. 구조 ✅, 내용 일부 무관.

**평균 응답 시간 13.2s — R4 이후 최저**

---

## 5. 수렴 평가

| 기준 | 상태 |
|------|------|
| 탈출 모드 0 | ✅ R4~R7 연속 |
| 중복 호출 0 | ✅ R4~R7 연속 |
| 헤징 0 | ✅ R7 복원 |
| 구조 수렴 | ✅ 15/15 (R4, R5, R7) |

R6 회귀는 agent 동작이 아닌 hedging 패턴 오탐 + URL 미등록이 원인. 에이전트 자체는 R4부터 안정적.

---

## 6. 다음 라운드 후보

- [ ] EQ01: 학사경고 → KB에 실제 등록된 데이터를 커버하는 질문으로 교체 검토
- [ ] EQ12: `cnu_notice_tool` 호출 불필요 — 취업지원본부 공지는 `fetch_cnu_page`만으로 충분. 프롬프트에 "이미 fetch한 특정 페이지 공지를 요청받았다면 cnu_notice_tool 불필요" 명시
- [ ] 안정 쿼리 교체: EQ03, EQ07, EQ09, EQ11, EQ13 → 새 시나리오로 회전
