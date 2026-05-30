# RoundBasedAgent 테스트 분석 — 2026-05-30

## 테스트 환경
- 모델: `qwen3:14b` (Ollama)
- RAG: OFF (도구만 사용, `use_rag=False`)
- `AGENT_MAX_ROUNDS=4`

---

## 테스트 결과 요약

| ID | 유형 | 쿼리 | 호출 도구 | 라운드 | 판정 |
|----|------|------|-----------|--------|------|
| TC01 | single | 정문→중앙도서관 이동시간 | `route_time_tool` | 1 | ✅ |
| TC02 | single | 오늘 점심 식단 | `cnu_menu_tool` | 1 | ✅ |
| TC03 | single | 충남대 최근 뉴스 | `web_search_tool` | 1 | ⚠️ |
| TC04 | chain2 | 컴공학부 공지 3개 제목 | `lookup_cnu_url` → `fetch_cnu_page` | 2 | ✅ |
| TC05 | chain2 | 카페 추천 + 도서관 이동시간 | `nearby_places_tool` → `route_time_tool` | 2 | ✅ |
| TC06 | chain2 | 저녁 식단 + 정문 맛집 | `cnu_menu_tool` + `nearby_places_tool` (병렬) | 1 | ✅ |
| TC07 | chain2 | 경영학부 교학팀 연락처 | `lookup_cnu_url` × 3 + `search_knowledge_base` | 4 | ❌ |
| TC08 | chain2 | 공대→농대 이동 + 식당 추천 | `route_time_tool` + `nearby_places_tool` (병렬) | 1 | ✅ |
| TC09 | chain3 | SW중심사업단 공지 | `lookup_cnu_url` → `search_knowledge_base` × 2 → `web_search_tool` | 4 | ⚠️ |
| TC10 | chain3 | 취업뉴스 + 취업지원센터 URL | `web_search_tool` × 4 + `lookup_cnu_url` × 4 (중복) | 4 | ❌ |

**통과: 6 / 경고: 2 / 실패: 2**

---

## 개별 결과 및 분석

### TC01 — route_time_tool 단일 호출 ✅
```
쿼리: 정문에서 중앙도서관까지 걸어서 얼마나 걸려?
도구: route_time_tool(origin=정문, destination=중앙도서관)
결과: 도보 약 6분 (직선거리 337m)
```
정상 동작. 1라운드에서 즉시 답변.

---

### TC02 — cnu_menu_tool 단일 호출 ✅
```
쿼리: 오늘 점심 식단 알려줘
도구: cnu_menu_tool(date_str=2026.05.30, meal_type=중식)
결과: 전 식당 "운영안함"
```
토요일이라 운영 안 하는 것으로 정상 동작. LLM이 "점심" → `meal_type=중식` 올바르게 변환.

---

### TC03 — web_search_tool 결과 혼용 ⚠️
```
쿼리: 충남대 최근 뉴스 검색해줘
도구: web_search_tool(query=충남대학교 최신 뉴스, search_type=news)
결과: "충남도립대 뷰티코디네이션학과" 뉴스를 충남대 뉴스로 답변
```
**문제**: Naver 뉴스 검색 결과에 "충남대학교"와 무관한 "충남도립대" 기사가 포함됨. LLM이 결과를 그대로 전달하여 오해를 유발.

**원인**: 검색 쿼리에 "충남대학교"가 포함돼도 Naver 알고리즘이 유사 기관 결과를 반환. 도구 결과를 LLM이 필터링 없이 전달.

---

### TC04 — lookup_cnu_url → fetch_cnu_page 2라운드 체인 ✅
```
쿼리: 컴퓨터인공지능학부 최신 공지 3개 제목 알려줘
Round 1: lookup_cnu_url(keyword=컴퓨터인공지능학부_notice) → URL 획득
Round 2: fetch_cnu_page(url=https://computer.cnu.ac.kr/.../notice.do) → 공지 목록
```
기대했던 2라운드 체인 완벽 동작. URL 탐색 → 페이지 스크래핑 순서 올바름.

---

### TC05 — nearby_places_tool → route_time_tool 2라운드 체인 ✅
```
쿼리: 정문 근처 카페 추천해줘. 거기서 중앙도서관까지 얼마나 걸려?
Round 1: nearby_places_tool(query=카페, location=충남대학교 정문) → 카페 5개
Round 2: route_time_tool(origin=정문, destination=중앙도서관) → 6분
```
2라운드 체인 동작. 단, `route_time_tool`의 origin이 "특정 카페 위치"가 아닌 "정문"으로 호출됨. 카페 좌표를 CAMPUS_COORDS에서 찾을 수 없어 LLM이 "정문"으로 대체한 것으로, 현실적인 한계.

---

### TC06 — 병렬 도구 호출 (1라운드) ✅
```
쿼리: 오늘 저녁 식단이랑 정문 근처 맛집도 같이 알려줘
Round 1: cnu_menu_tool(석식) + nearby_places_tool(맛집, 정문) 동시 호출
```
독립적인 두 질문을 1라운드에서 병렬 처리. 효율적 동작.

---

### TC07 — 연락처 조회 실패 + 환각 ❌
```
쿼리: 경영학부 홈페이지에서 교학팀 연락처 찾아줘
Round 1: lookup_cnu_url(경영학부) → URL 획득
Round 2: lookup_cnu_url(교학팀) → 실패
Round 3: search_knowledge_base(경영학부 교학팀 연락처) → 관련 없는 결과
Round 4: lookup_cnu_url(경영학부 교학팀 연락처) → 실패
```
**문제 1**: URL을 찾은 후 `fetch_cnu_page`를 호출했어야 하는데, 다른 키워드로 재검색 반복.

**문제 2**: 최종 답변에서 `"0415-850-4011"`, `"biz@knu.ac.kr"` 등 **가짜 연락처 제공** (경북대 메일 도메인 `knu.ac.kr`를 충남대로 오인). 심각한 환각.

**원인**: `fetch_cnu_page`가 시스템 프롬프트 지시에서 "URL을 찾으면 바로 페이지를 가져와라" 규칙이 명시적으로 없음. LLM이 더 구체적인 키워드로 계속 URL을 찾으려 함.

---

### TC08 — 병렬 도구 호출 (1라운드) ✅
```
쿼리: 공대에서 농대까지 얼마나 걸려? 그리고 농대 근처 식당도 추천해줘
Round 1: route_time_tool(공대→농대) + nearby_places_tool(식당, 농대) 동시 호출
```
2개 독립 질문을 1라운드에서 병렬 처리. route_time_tool 결과 정확 (12분, 649m).

단, nearby_places_tool 결과가 농대 근처가 아닌 충남대 전체 상권 기준 (고정 쿼리 `"대전 충남대학교 식당"`)으로 반환됨. 캠퍼스 내 세부 위치 구분 불가.

---

### TC09 — urls.py 데이터 누락 ⚠️
```
쿼리: 소프트웨어중심사업단 최신 공지사항 내용 알려줘
Round 1: lookup_cnu_url(소프트웨어중심사업단) → 실패
Round 2: search_knowledge_base → 관련 없는 결과
Round 3: web_search_tool → 관련 없는 결과
Round 4: search_knowledge_base → 반복
```
**문제**: `urls.py`에 "소프트웨어중심사업단" 항목이 없음. URL을 찾지 못해 fetch 불가.

**결과**: LLM이 "정보 없음"으로 솔직하게 답변 (환각 없음). 하지만 사용자 의도를 전혀 충족하지 못함.

**해결**: urls.py에 SW중심사업단 URL 추가 필요.

---

### TC10 — 교차 라운드 중복 도구 호출 ❌
```
쿼리: 충남대 취업 관련 최신 뉴스 검색하고 취업지원센터 홈페이지 주소도 찾아줘
Round 1: web_search_tool(충남대 취업) + lookup_cnu_url(취업지원센터) → 실패
Round 2: lookup_cnu_url(취업지원본부) + web_search_tool(다른 쿼리)
Round 3: web_search_tool(Round 1과 동일) + lookup_cnu_url(Round 1과 동일) ← 중복!
Round 4: web_search_tool(Round 1과 동일) + lookup_cnu_url(Round 2와 동일) ← 중복!
총 8회 도구 호출 (실질 중복 4회)
```
**문제**: 교차 라운드 중복 호출 발생. "이미 호출한 도구" 가드가 **직전 라운드만 추적**하므로, 2라운드 이전의 호출 이력을 모름.

**원인 (`chain.py` 내부)**:
```python
# _build_system의 already 변수는 prev_round_raw만 참조
names = list(dict.fromkeys(
    r["tool_name"] for r in current_raw  # ← 직전 라운드만
    ...
))
```
전체 `all_tool_calls`의 `(tool_name, tool_args)` 조합을 누적 추적하지 않음.

**해결 방향**: `run()` 메서드에서 `all_tool_calls`의 `(name, frozenset(args))` 해시를 누적하여 `_build_system`에 전달, 전 라운드 전체 호출 이력 표시.

---

## 문제 분류

### 🔴 Critical (즉시 수정 필요)

| 번호 | 문제 | 케이스 |
|------|------|--------|
| P1 | **교차 라운드 중복 도구 호출** — 4라운드 동안 동일 쿼리를 반복 호출 | TC10 |
| P2 | **연락처 환각** — URL 조회 후 fetch 미실행, 가짜 번호/이메일 생성 | TC07 |

### 🟡 Medium (개선 권장)

| 번호 | 문제 | 케이스 |
|------|------|--------|
| P3 | `lookup_cnu_url` 성공 후 `fetch_cnu_page` 미호출 — 시스템 프롬프트 규칙 부재 | TC07 |
| P4 | `nearby_places_tool` 위치 고정 — 캠퍼스 내 세부 위치 구분 불가 (모두 충남대 전체로 검색) | TC05, TC08 |

### 🟢 Low (데이터 보완)

| 번호 | 문제 | 케이스 |
|------|------|--------|
| P5 | `urls.py` 누락 항목 — SW중심사업단, 취업지원센터 등 | TC09, TC10 |
| P6 | Naver 뉴스 검색 결과에 유사 기관(충남도립대 등) 혼입 | TC03 |

---

## 수정 방향

### P1 수정 (`chain.py`) — 전 라운드 중복 방지
`_build_system`에 전체 호출 이력 `seen_calls: set[tuple]` 전달:
```python
seen = {(r["tool_name"], repr(sorted(r["tool_args"].items()))) for r in all_tool_calls}
# _build_system에서 seen 기반으로 already 목록 구성
```

### P2/P3 수정 (`chain.py`) — 시스템 프롬프트 규칙 추가
`_build_system` 지시 항목에 규칙 추가:
```
4. lookup_cnu_url로 URL을 찾았으면 반드시 다음 라운드에서 fetch_cnu_page를 호출해 내용을 확인하세요.
5. 연락처·전화번호는 반드시 fetch_cnu_page로 확인한 내용만 제공하세요. 추측하거나 생성하지 마세요.
```

### P5 수정 (`urls.py`) — URL 항목 추가
- 충남대 SW중심사업단: `https://swuniv.cnu.ac.kr/`
- 취업지원본부: `https://career.cnu.ac.kr/`
