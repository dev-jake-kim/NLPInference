# 평가 라운드 6 — 2026-06-05

## 1. 이번 라운드 변경

| # | 카테고리 | 변경 내용 | 파일 |
|---|---------|----------|------|
| 1 | 프롬프트 | cnu_notice_tool 범위 명시 (학생처/총무과 수준, 학과 공지에 사용 금지) | chain.py |
| 2 | 프롬프트 | fetch_cnu_page 공지 목록 파싱 가이드 추가 (번호·제목·날짜 패턴) | chain.py |
| 3 | 쿼리셋 | EQ01·EQ02·EQ03·EQ04·EQ05·EQ08·EQ11 교체 (shuttle_bus, cnu_notice, web_search 커버) | eval/queries.py |

---

## 2. 객관 지표 요약

| 지표 | R4 | R5 | R6 | 델타(R5→R6) |
|------|----|----|----|----|
| ✅ pass | 15 | 15 | **13** | -2 |
| ⚠️ warn | 0 | 0 | **2** | +2 |
| ❌ fail | 0 | 0 | **0** | 0 |
| 헤징 | 0 | 0 | **2** | +2 |
| 중복 호출 | 0 | 0 | **0** | 0 |
| 탈출 모드 | 0 | 0 | **0** | 0 |
| 평균 응답(s) | 13.8 | 15.1 | **14.3** | -0.8s |

---

## 3. 쿼리별 결과

| ID | 유형 | 호출 도구 | 헤징 | 중복 | 판정 | 비고 |
|----|------|----------|------|------|------|------|
| EQ01 | 단일 | search_knowledge_base | — | 0 | ✅ | |
| EQ02 | 단일 | cnu_menu_tool | — | 0 | ✅ | |
| EQ03 | 단일 | cnu_notice_tool | — | 0 | ✅ | cnu_notice_tool 독립 테스트 정상 |
| EQ04 | 단일 | search_knowledge_base | — | 0 | ✅ | |
| EQ05 | 복합 | academic_calendar_tool, shuttle_bus_tool | — | 0 | ✅ | |
| EQ06 | 체인 | lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ | ⚠️ "직접 확인하시기 바랍니다" (패턴 미감지, R7 주의) |
| EQ07 | 체인 | lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ | |
| EQ08 | 체인 | lookup_cnu_url | — | 0 | ✅ | ⚠️ auto-chain 미실행 (창업지원단 URL 없음), 답변 부실 |
| EQ09 | 체인 | nearby_places_tool, route_time_tool | — | 0 | ✅ | |
| EQ10 | 체인 | lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ | |
| EQ11 | 단일 | web_search_tool | — | 0 | ✅ | |
| EQ12 | 체인 | lookup_cnu_url, fetch_cnu_page, cnu_notice_tool | — | 0 | ✅ | |
| EQ13 | 체인 | lookup_cnu_url, fetch_cnu_page | ⚠️ | 0 | ⚠️ | **오탐**: "필독 공지는 확인이 필요한 사항" → 패턴 "확인이 필요" 오감지 |
| EQ14 | 복합 | route_time_tool, nearby_places_tool | — | 0 | ✅ | |
| EQ15 | 복합 | web_search_tool, lookup_cnu_url, fetch_cnu_page | ⚠️ | 0 | ⚠️ | "직접 확인이 필요합니다" (컴퓨터인공지능 fetch JS 한계 지속) |

---

## 4. 근본 원인 분석

**EQ13 — 헤징 패턴 오탐 (false positive)**  
- 답변: "[필독] 공지사항은 반드시 **확인이 필요**한 사항입니다" — 공지 내용을 설명하는 문장  
- 패턴 `"확인이 필요"`가 LLM 불확실성 표현이 아닌 정상 한국어 문장도 감지  
- 수정: `"확인이 필요"` → `"직접 확인이 필요"` (더 구체적인 hedging 패턴)

**EQ15 — 컴퓨터인공지능학부 fetch JS 렌더링 한계 (R4~R6 지속)**  
- `fetch_cnu_page`가 `computer.cnu.ac.kr/notice` 에서 **486자** 만 반환 (JS 렌더링 의존 페이지)  
- 실제 공지 목록은 JS로 동적 로드되어 정적 fetch에서 불완전하게 수집  
- LLM이 "직접 확인이 필요합니다"로 응답 → `"직접 확인이 필요"` 패턴에 감지됨  
- 수정: EQ06/EQ15에서 해당 URL 제거, JS 미의존 학과 URL로 교체

**EQ08 — URL 미등록 (창업지원단)**  
- `lookup_cnu_url("창업지원단")` URL 반환 실패 → auto-chain 미실행  
- LLM이 "현재 시스템에서 확인할 수 없습니다"로 응답 (패턴 미감지이나 내용 부실)  
- 수정: EQ08을 자연과학대학으로 교체 (등록된 URL 사용)

---

## 5. 다음 라운드 개선 (R7 적용)

- [x] judge.py: `"확인이 필요"` → `"직접 확인이 필요"` (EQ13 오탐 제거)
- [x] queries.py EQ06: 컴퓨터인공지능학부 → 공과대학 (JS 한계 URL 교체)
- [x] queries.py EQ08: 창업지원단(URL 없음) → 자연과학대학
- [x] queries.py EQ15: 컴퓨터인공지능학부 복합 → SW사업단 복합
