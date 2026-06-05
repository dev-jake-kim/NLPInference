# 평가 라운드 5 — 2026-06-05

## 1. 이번 라운드 변경

| # | 카테고리 | 변경 내용 | 파일 |
|---|---------|----------|------|
| 1 | 쿼리셋 | EQ01·EQ03·EQ04·EQ11·EQ13 교체 — search_knowledge_base 2개 신규 커버 | eval/queries.py |

---

## 2. 객관 지표 요약

| 지표 | R3 | R4 | R5 | 델타(R4→R5) |
|------|----|----|----|----|
| ✅ pass | 2 | **15** | **15** | 0 |
| ⚠️ warn | 9 | **0** | **0** | 0 |
| ❌ fail | 4 | **0** | **0** | 0 |
| 헤징 | — | **0** | **0** | 0 |
| 중복 호출 | 17 | **0** | **0** | 0 |
| 탈출 모드 | 12 | **0** | **0** | 0 |
| 평균 응답(s) | 36.6 | **13.8** | **15.1** | +1.3s |

---

## 3. 쿼리별 결과

| ID | 유형 | 호출 도구 | 헤징 | 중복 | 판정 | 답변 품질 비고 |
|----|------|----------|------|------|------|------|
| EQ01 | 단일 | search_knowledge_base | — | 0 | ✅ | ⚠️ "45학점" — 실제 졸업학점(130+)과 괴리 (KB 내용 문제) |
| EQ02 | 단일 | cnu_menu_tool | — | 0 | ✅ | |
| EQ03 | 단일 | cnu_menu_tool | — | 0 | ✅ | |
| EQ04 | 단일 | search_knowledge_base | — | 0 | ✅ | ⚠️ 프랑스어불문학과 장학금 공고 반환 — 일반 장학 조건 아님 |
| EQ05 | 단일 | academic_calendar_tool | — | 0 | ✅ | |
| EQ06 | 체인 | lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ | ⚠️ "수집된 정보에 포함되어 있지 않습니다" + URL 리다이렉트 (R4와 동일) |
| EQ07 | 체인 | lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ | |
| EQ08 | 체인 | lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ | |
| EQ09 | 체인 | nearby_places_tool, route_time_tool | — | 0 | ✅ | |
| EQ10 | 체인 | lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ | 응답 33.2s — fetch 네트워크 지연 |
| EQ11 | 단일 | nearby_places_tool | — | 0 | ✅ | |
| EQ12 | 체인 | lookup_cnu_url, fetch_cnu_page, cnu_notice_tool | — | 0 | ✅ | ⚠️ cnu_notice_tool이 학교 전체 공지 반환 (취업지원본부 공지 아님) |
| EQ13 | 체인 | lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ | |
| EQ14 | 복합 | route_time_tool, nearby_places_tool | — | 0 | ✅ | |
| EQ15 | 복합 | web_search_tool, lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ | ⚠️ 컴퓨터인공지능학부 부분 → URL만 반환 (EQ06과 동일 원인) |

---

## 4. 근본 원인 분석

**구조 지표 2라운드 연속 완전 통과 — SingleRoundAgent 안정화 확인**

### 답변 내용 품질 이슈 (구조 ✅, 내용 ⚠️)

**[A] EQ06/EQ15 — 컴퓨터인공지능학부 fetch 파싱 실패 (R4→R5 지속)**  
- `lookup_cnu_url`이 `https://computer.cnu.ac.kr/computer/notice/notice.do` 반환.  
- `fetch_cnu_page`가 해당 URL을 요청하지만 파싱 결과에 공지 제목이 포함되지 않음.  
- 원인 후보: 해당 페이지가 JavaScript 렌더링 의존적이거나, fetch 파서가 특정 테이블 구조를 인식 못함.  
- 결과: LLM이 "수집된 정보에 포함되어 있지 않습니다" 후 URL만 안내.

**[B] EQ01 — search_knowledge_base 내용 부정확**  
- "45학점"은 충남대 졸업요건(통상 130~140학점)과 맞지 않음.  
- KB에 인덱싱된 문서가 특정 세부 규정(전공 최소 이수 기준 등) 조각을 반환한 것으로 추정.  
- search_knowledge_base가 FAQ형 구조화 데이터가 아닌 원문 공고 문서를 검색하는 구조적 한계.

**[C] EQ04 — search_knowledge_base 관련성 부족**  
- "장학금 조건" 질문에 프랑스어불문학과 특정 장학 프로그램 공고를 반환.  
- 장학금 일반 조건은 KB에 별도 항목으로 없고, 검색어 매칭으로 가장 가까운 공고를 반환한 결과.

**[D] EQ12 — cnu_notice_tool 범위 미스매치**  
- `cnu_notice_tool`은 학교 전체 공지(학생처/총무과 등)를 반환하도록 설계됨.  
- "취업지원본부 공지"를 요청했지만 `fetch_cnu_page`가 취업지원본부 공지 페이지를 성공적으로 가져왔음에도 LLM이 `cnu_notice_tool`을 추가로 호출해 전체 공지를 병합.  
- 혼재된 출처를 LLM이 통합하면서 취업 공지 대신 학생처 공지가 앞에 표시됨.

---

## 5. 수렴 평가

| 기준 | 상태 |
|------|------|
| 탈출 모드 0 | ✅ (R4~R5 연속) |
| 중복 호출 0 | ✅ (R4~R5 연속) |
| 헤징 0 | ✅ (R4~R5 연속) |
| 2라운드 연속 유의미한 구조 개선 없음 | ✅ 수렴 |
| 주요 답변 품질 이슈 없음 | ❌ EQ06 fetch 파싱, EQ01/EQ04 KB 내용 |

**구조 수렴 완료. 잔여 이슈는 아키텍처가 아닌 데이터/도구 계층 문제.**

---

## 6. 다음 라운드 개선 후보

- [ ] EQ06 fetch: `fetch_cnu_page` 파서가 `computer.cnu.ac.kr` 공지 테이블 구조 파싱 가능한지 확인 → JS 렌더링 필요 시 URL 교체 또는 파서 보완
- [ ] EQ01/EQ04: `search_knowledge_base` KB에 구조화된 졸업요건/장학금 FAQ 항목 추가 (현재는 공고 원문만 인덱싱)
- [ ] EQ12: `cnu_notice_tool` 를 복합 질문에서 중복 호출하지 않도록 `_build_tool_system` 프롬프트에 명시 (도구 결과 있으면 재호출 금지)
