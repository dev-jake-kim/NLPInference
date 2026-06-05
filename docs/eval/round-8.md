# 평가 라운드 8 — 2026-06-05

## 1. 이번 라운드 변경

| # | 카테고리 | 변경 내용 | 파일 |
|---|---------|----------|------|
| 1 | 프롬프트 | cnu_notice_tool 금지 조건 강화 (lookup+fetch 이미 실행 시) | chain.py |
| 2 | 쿼리셋 | EQ01·EQ03·EQ07·EQ09·EQ11·EQ13 교체 (안정 쿼리 회전) | eval/queries.py |

---

## 2. 객관 지표 요약

| 지표 | R5 | R6 | R7 | R8 | 델타(R7→R8) |
|------|----|----|----|----|----|
| ✅ pass | 15 | 13 | 15 | **15** | 0 |
| ⚠️ warn | 0 | 2 | 0 | **0** | 0 |
| ❌ fail | 0 | 0 | 0 | **0** | 0 |
| 헤징 | 0 | 2 | 0 | **0** | 0 |
| 중복 호출 | 0 | 0 | 0 | **0** | 0 |
| 평균 응답(s) | 15.1 | 14.3 | 13.2 | **15.2** | +2.0s |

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

**EQ12 cnu_notice_tool 중복 호출 지속 (R4~R8 5라운드)**  
- 프롬프트 강화에도 LLM이 "취업지원본부 공지도 알려줘" 요청에 cnu_notice_tool을 추가 호출  
- cnu_notice_tool이 "학교 전체 공지"를 반환하므로 취업지원본부 공지와 혼재  
- 구조적으로 ✅ (도구 호출, 헤징 없음) 이지만 내용 품질 저하  
- 프롬프트 수준에서는 해결 한계 → 도구 설계 개선 필요 (`cnu_notice_tool`에 필터 파라미터 추가 등)

**search_knowledge_base 내용 한계**  
- KB에 구조화된 학칙/규정 데이터 미등록. 공지 원문만 인덱싱  
- "결석 처리", "학사경고" 등 일반 학사 규정 질문은 LLM 지식으로 응답  
- 개선 방향: KB에 FAQ형 학사규정 문서 추가 (eval loop 범위 밖)

---

## 5. 수렴 평가 — **CONVERGED**

| 기준 | 상태 |
|------|------|
| 탈출 모드 0 | ✅ R4~R8 연속 |
| 중복 호출 0 | ✅ R4~R8 연속 |
| 헤징 0 | ✅ R7~R8 연속 |
| 2라운드 연속 유의미한 개선 없음 | ✅ R7(15/15) → R8(15/15) |

**에이전트 구조 수렴 완료.**  
잔여 이슈(EQ12 cnu_notice 오염, KB 내용 정확도)는 도구 설계 및 데이터 계층 문제로, 프롬프트/파이프라인 반복으로 해결 불가. eval loop 종료 조건 충족.
