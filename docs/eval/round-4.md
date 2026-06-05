# 평가 라운드 4 — 2026-06-05

## 1. 이번 라운드 변경

| # | 카테고리 | 변경 내용 | 파일 |
|---|---------|----------|------|
| 1 | 아키텍처 | RoundBasedAgent(4-round 루프) → SingleRoundAgent(2-call) | chain.py |
| 2 | 아키텍처 | 탈출 모드(_build_escape_system) 제거, lookup→fetch 자동 체인 추가 | chain.py |
| 3 | 평가 기준 | escape_mode 제거, 판정 기준 재정의 (도구 미호출·헤징·중복) | eval/run_eval.py, eval/judge.py |

---

## 2. 객관 지표 요약

| 지표 | R0 | R1 | R2 | R3 | R4 | 델타(R3→R4) |
|------|----|----|----|----|----|----|
| ✅ pass | 1 | 4 | 5 | 2 | **15** | **+13** |
| ⚠️ warn | 4 | 4 | 6 | 9 | **0** | -9 |
| ❌ fail | 10 | 7 | 4 | 4 | **0** | -4 |
| 헤징 | — | — | — | — | **0** | — |
| 중복 호출 | 30 | 23 | 18 | 17 | **0** | -17 |
| 탈출 모드 | 9 | 7 | 5 | 12 | **0** | -12 |
| 평균 응답(s) | — | — | — | 36.6 | **13.8** | **-22.8s** |

---

## 3. 쿼리별 결과

| ID | 유형 | 호출 도구 | 헤징 | 중복 | 판정 |
|----|------|----------|------|------|------|
| EQ01 | 단일 | route_time_tool | — | 0 | ✅ |
| EQ02 | 단일 | cnu_menu_tool | — | 0 | ✅ |
| EQ03 | 단일 | web_search_tool | — | 0 | ✅ |
| EQ04 | 단일 | route_time_tool | — | 0 | ✅ |
| EQ05 | 단일 | academic_calendar_tool | — | 0 | ✅ |
| EQ06 | 체인 | lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ |
| EQ07 | 체인 | lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ |
| EQ08 | 체인 | lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ |
| EQ09 | 복합 | nearby_places_tool, route_time_tool | — | 0 | ✅ |
| EQ10 | 체인 | lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ |
| EQ11 | 단일 | shuttle_bus_tool | — | 0 | ✅ |
| EQ12 | 체인 | lookup_cnu_url, fetch_cnu_page, cnu_notice_tool | — | 0 | ✅ |
| EQ13 | 단일 | cnu_notice_tool | — | 0 | ✅ |
| EQ14 | 복합 | route_time_tool, nearby_places_tool | — | 0 | ✅ |
| EQ15 | 복합 | web_search_tool, lookup_cnu_url, fetch_cnu_page | — | 0 | ✅ |

---

## 4. 근본 원인 분석

**15/15 완전 통과 — SingleRoundAgent 아키텍처 효과**

- **중복 0 달성**: 라운드 루프 자체가 없어지므로 동일 도구 재호출이 구조적으로 불가능.
- **탈출 모드 0 달성**: 탈출 경로 제거. 도구 결과 유무와 무관하게 2nd call에서 항상 답변 생성.
- **자동 체인 정상 작동**: EQ06, EQ07, EQ08, EQ10, EQ12, EQ15 모두 `lookup_cnu_url → fetch_cnu_page` 자동 실행.
- **복합 도구 선택**: EQ12에서 LLM이 `lookup_cnu_url` + `cnu_notice_tool`을 동시 선택해 홈페이지 주소와 공지를 한 번에 처리.
- **응답 시간 -62%**: 평균 36.6s → 13.8s. LLM 호출 횟수가 최대 8회 → 2회로 고정된 효과.

**EQ06 답변 품질 주의**: fetch_cnu_page가 공지 목록 페이지를 가져왔으나 LLM이 "수집된 정보에 포함되어 있지 않습니다"로 응답. 해당 페이지의 HTML 파싱 결과가 제목 목록을 충분히 담지 못했을 가능성. 도구 선택은 정상이므로 fetch 파싱 품질 문제.

**미커버 도구**: `search_knowledge_base` 가 15개 쿼리 중 한 번도 호출되지 않음. 다음 라운드에서 반드시 커버 필요.

---

## 5. 쿼리셋 교체 (Round 5)

안정적으로 통과한 단순 단일 도구 쿼리 5개 교체 + `search_knowledge_base` 2개 신규 추가.

| 교체 | 기존 쿼리 | 새 쿼리 | 새 도구 |
|------|---------|---------|--------|
| EQ01 | 정문→중앙도서관 도보 시간 | 충남대 졸업요건 최소 학점이 몇 학점이야? | search_knowledge_base (topic='졸업요건') |
| EQ04 | 생활관→공학대학 도보 시간 | 장학금 받으려면 어떤 조건이 필요해? | search_knowledge_base (topic='장학금') |
| EQ11 | 셔틀버스 정류장·시간표 | 공대 근처 스터디카페 어디 있어? | nearby_places_tool |
| EQ13 | 학교 전체 공지 최근 3개 | 사범대학 최신 공지사항 알려줘 | lookup_cnu_url → fetch_cnu_page |
| EQ03 | 충남대 최신 뉴스 검색 | 오늘 생활관 저녁 메뉴 뭐야? | cnu_menu_tool |

---

## 6. 다음 라운드 개선 후보

- [x] queries.py: EQ01·EQ03·EQ04·EQ11·EQ13 교체 → search_knowledge_base 커버
- [ ] EQ06 fetch 파싱: 컴퓨터인공지능학부 공지 페이지 파싱 결과 확인 → urls.py 또는 fetch 로직 점검
- [ ] 응답 시간 모니터링: academic_calendar(25s), lookup+fetch(33s) — 네트워크 지연 vs LLM 처리 시간 분리
