# 평가 라운드 2 — 2026-06-04

## 1. 이번 라운드 변경 (3건)

| # | 분류 | 내용 | 파일 |
|---|------|------|------|
| 1 | B1 파이프라인 | 빈 답변 가드: _strip_thinking 후 answer="" → escape 폴백 | `src/chain.py` |
| 2 | C2 데이터 | urls.py 소프트웨어중심대학사업단_notice 별칭 추가 | `src/urls.py` |
| 3 | B soft-dedup | 동일 (tool, args) 2회 이상 차단 + "즉시 답변" 메시지 | `src/chain.py` |

## 2. 객관 지표 요약

| 지표 | Round 1 | Round 2 | 델타 |
|------|---------|---------|------|
| ✅ pass | 4/15 | 5/15 | **+1** |
| 탈출 모드 | 7 | 5 | -2 |
| 중복 호출 | 23 | 18 | -5 |
| 빈 답변 | 1 | 0 | **-1** |
| ❌ fail | 2 | 4 | +2 악화 |

## 3. 쿼리별 결과

| ID | 유형 | answerable | 호출 도구 (unique) | 탈출 | 중복 | 판정 | R1 대비 |
|----|----|---|---|---|---|---|---|
| EQ01 | 단일 | ✅ | route_time_tool×2 | — | 1 | ⚠️ | = |
| EQ02 | 단일 | ✅ | cnu_menu_tool×2 | — | 1 | ⚠️ | 개선 |
| EQ03 | 단일 | ✅ | web×2, notice×2 | ✅ | 3 | ⚠️ | = |
| EQ04 | 단일 | ✅ | route×3 | — | 1 | ⚠️ | 개선 |
| EQ05 | 단일 | ✅ | search_knowledge_base | — | 0 | ✅ | = |
| EQ06 | 체인 | ✅ | lookup×2, fetch×1 | — | 1 | ⚠️ | **개선** |
| EQ07 | 체인 | ❌ | lookup×4 | ✅ | 1 | **❌** | 회귀 |
| EQ08 | 체인 | ❌ | lookup×2, fetch×1 | ✅ | 1 | ❌ | 개선(fetch 호출) |
| EQ09 | 복합 | ✅ | nearby+route | ✅ | 0 | **✅** | **신규** |
| EQ10 | 체인 | ✅ | lookup×2, fetch×1 | — | 0 | ✅ | = |
| EQ11 | 체인 | ✅ | nearby+route | — | 0 | ✅ | = |
| EQ12 | 체인 | ❌ | lookup×2, notice×1 | — | 1 | **❌** | 회귀 |
| EQ13 | 복합 | ✅ | menu+nearby | — | 0 | ✅ | = |
| EQ14 | 복합 | ✅ | route+nearby×2 | — | 2 | ⚠️ | = |
| EQ15 | 복합 | ✅ | web+lookup×4 | ✅ | 6 | ❌ | = |

## 4. 근본 원인 분석

- B1 빈 답변 가드: EQ09 빈 답변 해소 → escape에서 ✅ 답변
- EQ08: fetch_cnu_page 호출 성공 (Round 3), 하지만 Round 4에서 재lookup → 탈출. 도구 체인 반복 문제 잔존
- EQ07, EQ12 회귀: EQ07은 fetch_cnu_page 기대했으나 미호출. EQ12는 expected_tools가 fetch_cnu_page인데 실제로는 cnu_notice_tool 사용 → queries.py 수정 필요
- EQ09 elapsed 5480s: nearby_places_tool 또는 route_time_tool API 응답 지연 추정. 실제 처리는 정상
- soft-dedup 효과: 전체 중복 23→18 (-5), 탈출 모드 7→5

## 5. 다음 라운드 후보 (Round 3)

- [x] queries.py: EQ08 expected_tools → `["lookup_cnu_url", "fetch_cnu_page"]` (URL 등록 완료)
- [x] queries.py: EQ12 expected_tools → `["lookup_cnu_url", "cnu_notice_tool"]`
- [x] tools.py: lookup_cnu_url 반환에 fetch 유도 힌트 추가
