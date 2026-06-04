# 평가 라운드 1 — 2026-06-04

## 1. 이번 라운드 변경 (3건)

| # | 분류 | 내용 | 파일 |
|---|------|------|------|
| 1 | A1 프롬프트 | 규칙 6: 수집된 결과 있으면 즉시 답변, 동일 도구 재호출 금지 | `src/chain.py` |
| 2 | A2 프롬프트 | 규칙 7: lookup_cnu_url 반환 URL → fetch_cnu_page 필수 | `src/chain.py` |
| 3 | A3 프롬프트 | 규칙 8: 복합 질문 하위 요구 각각 별도 도구 호출 | `src/chain.py` |

## 2. 객관 지표 요약

| 지표 | Round 0 | Round 1 | 델타 |
|------|---------|---------|------|
| ✅ pass | 1/15 | 4/15 | **+3** |
| 탈출 모드 | 9 | 7 | -2 |
| 중복 호출 | 30 | 23 | -7 |
| 빈 답변 | 0 | 1 | +1 |
| 평균 응답(s) | 34.0 | 37.3 | +3.3 |

## 3. 쿼리별 결과

| ID | 유형 | answerable | 호출 도구 (unique) | 탈출 | 중복 | 판정 | R0 대비 |
|----|----|---|---|---|---|---|---|
| EQ01 | 단일 | ✅ | route_time_tool×2 | — | 1 | ⚠️ | = |
| EQ02 | 단일 | ✅ | cnu_menu_tool×4 | ✅ | 3 | ⚠️ | **회귀** |
| EQ03 | 단일 | ✅ | web_search_tool×4 | ✅ | 3 | ⚠️ | = |
| EQ04 | 단일 | ✅ | route_time_tool×4 | ✅ | 2 | ⚠️ | = |
| EQ05 | 단일 | ✅ | search_knowledge_base | — | 0 | ✅ | = |
| EQ06 | 체인 | ✅ | lookup×2, fetch×1 | ✅ | 1 | ⚠️ | = |
| EQ07 | 체인 | ❌ | lookup×3, fetch×1 | ✅ | 1 | ⚠️ | **개선** |
| EQ08 | 체인 | ❌ | lookup×4 | ✅ | 2 | ❌ | = |
| EQ09 | 복합 | ✅ | nearby+route | — | 0 | ⚠️ | = |
| EQ10 | 체인 | ✅ | lookup×2, fetch×1 | — | 0 | **✅** | **신규** |
| EQ11 | 체인 | ✅ | nearby+route | — | 0 | **✅** | **신규** |
| EQ12 | 체인 | ❌ | lookup×2, fetch×1 | ✅ | 2 | ⚠️ | = |
| EQ13 | 복합 | ✅ | menu+nearby | — | 0 | **✅** | **신규** |
| EQ14 | 복합 | ✅ | route+nearby×2 | — | 2 | ⚠️ | = |
| EQ15 | 복합 | ✅ | web+lookup×4 | ✅ | 6 | ❌ | = |

## 4. 근본 원인 분석

- 규칙 7·8 효과: EQ10(lookup→fetch 체인), EQ11(복합 두 도구), EQ13(복합 두 도구) 신규 통과
- EQ02 회귀: cnu_menu_tool 결과를 받고도 4라운드 재호출 → 규칙 6이 단일 도구에 약함
- EQ15: web_search+lookup 반복 후 fetch_cnu_page 미전환 → soft-dedup 필요
- EQ09 빈 답변: thinking 모드에서 `<think>` 블록만 생성, answer="" → 빈 답변 가드 필요

## 5. 다음 라운드 후보 (Round 2)

- [x] B1: 빈 답변 가드 (EQ09 fix)
- [x] C2: urls.py SW중심사업단_notice 추가 (EQ08 개선)
- [x] B soft-dedup: 동일 (tool, args) 2회 이상 차단
