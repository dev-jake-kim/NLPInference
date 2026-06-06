---
name: eval-loop
description: 충봇(NLPInference) 반복 평가-개선 루프. 15개 쿼리셋 고정 → run_eval.py 실행 → Claude가 결과 직접 분석 → 최대 3건 변경 → 재테스트 → MD 기록 → 쿼리셋 교체 순환
argument-hint: "[--round <N>] [--queries <path>] [--skip-baseline]"
level: 3
---

<Purpose>
충남대 챗봇(충봇)의 답변 품질을 정성적으로 분석하고 반복 개선한다.
- run_eval.py 로 쿼리셋을 실행해 tool_calls + answer + elapsed 수집
- Claude Code가 결과 JSON을 직접 읽고 미흡한 점·개선 포인트를 도출
- 외부 judge LLM 없이 운영 (judge.py는 stub)
- 라운드당 최대 3건 변경으로 회귀 원인 추적 가능하게 유지
</Purpose>

<Use_When>
- 충봇 답변 품질을 체계적으로 점검하고 싶을 때
- 프롬프트/파이프라인/도구 변경 전후를 비교하고 싶을 때
- 새로운 쿼리셋으로 에이전트 동작을 체계적으로 점검하고 싶을 때
</Use_When>

<Do_Not_Use_When>
- eval/ 모듈(run_eval.py, queries.py)이 아직 설치되지 않은 경우 — 먼저 인프라 구축 필요
- Ollama(qwen3:14b) 서버가 다운된 경우 — 챗봇 자체가 동작하지 않음
</Do_Not_Use_When>

<Principles>
1. Claude가 직접 판단 — tool_calls, answer, elapsed, 탈출모드 여부를 결과 JSON에서 읽고 분석
2. 증거 우선 — 모든 개선 제안은 실제 tool_call 로그 + 답변 본문에 근거
3. 소량 변경 — 라운드당 최대 3건. 회귀 원인 특정 가능하게
4. 도구 유연성 — expected_tools와 다르더라도 질문 의도에 맞으면 합리적으로 판단
5. 탈출 모드도 평가 — 탈출 모드 답변도 품질 분석 대상에 포함
</Principles>

<Infrastructure>
- eval/judge.py      : stub (자동 채점 없음, Claude가 직접 분석)
- eval/run_eval.py   : 쿼리셋 실행 + 도구 호출 기록 + 결과 JSON/MD 저장
- eval/queries.py    : 테스트 쿼리셋 정의 (EQ01~EQ15)
- docs/eval/         : round-{N}.md, round-{N}.json, score-trend.md 산출물
- src/docs/eval/     : run_eval.py 실행 시 저장 위치 (src/ 기준 상대경로)
- chain.py run_chain : use_rag=False, seed 고정 권장
</Infrastructure>

<EvalRubric>
## 개선 목표 (우선순위 순)

1. **탈출 모드 최소화** — 탈출 모드는 도구 없이 생성하는 hallucination 답변.
   정상 경로(도구 호출 → 결과 기반 답변)로 해결해야 함.
   탈출 모드 발생 = ❌

2. **답변 자신감** — 도구 결과가 있으면 그 결과에 근거해 확신 있게 답해야 함.
   "정확하지 않을 수 있습니다", "확인이 필요합니다" 등 헤징 표현 = ⚠️
   (answerable=False 쿼리는 "찾을 수 없습니다" 같은 factual 부재 표현은 OK)

3. **도구 사용 정확성** — expected_tools와 달라도 되지만, 호출한 도구가
   질문 의도에 맞는 이유가 있어야 함. 도구 미호출 = ❌
   도구 선택 이유 분석은 ANALYZE 단계에서 Claude가 직접 수행.

## 판정 기준

| 판정 | 조건 |
|------|------|
| ✅ | 도구 호출 + 탈출 없음 + 헤징 없음 + 중복 0 + 내용 있음 |
| ⚠️ | 도구 호출했지만 헤징 있음 또는 중복 > 0 |
| ❌ | 탈출 모드 OR 도구 미호출 OR 빈 답변 |

## 자동 수집 지표 (run_eval.py)

- `escape_mode`: 탈출 모드 발생 여부 (chain.py 플래그)
- `hedging`: 답변 내 헤징 표현 감지 여부 (judge.py 규칙 기반)
- `tool_names`: 실제 호출된 도구 목록
- `duplicates`: 동일 인자 중복 호출 수
- `elapsed`: 응답 시간(초)
- `empty_answer`: 빈 답변 여부

## Claude 분석 기준 (ANALYZE 단계)

- 탈출 모드 원인: 도구 차단? 라운드 소진? 빈 답변 폴백?
- 헤징 원인: 도구 결과 부재? LLM 성향?
- 도구 선택 이유: 질문 의도와 도구 기능이 맞는가?
- 체인 미완성: lookup 후 fetch 미호출 등 중간 단계 누락
</EvalRubric>

<QuerysetDesign>
난이도 분포 (15개 기준):
- single    (30%, ~5개) : 단일 도구 1회로 해결
- chain     (45%, ~7개) : 한 도구 결과가 다음 도구 입력이 되는 순차 의존
- composite (25%, ~3개) : 독립 하위 질문 2개 이상 병렬 처리

설계 원칙:
- 10개 도구(route_time, nearby_places, web_search, cnu_menu, lookup_cnu_url,
  fetch_cnu_page, search_knowledge_base, academic_calendar, cnu_notice, shuttle_bus) 고르게 커버
- answerable: true/false 메타 부여 (데이터 부재 vs 에이전트 결함 분리)
- answerable:false — 정직한 "확인 불가" 답변이 올바른 답
</QuerysetDesign>

<RoundWorkflow>
각 라운드는 아래 순서로 진행:

  1. RUN     — src/ 디렉토리에서 run_eval.py 실행
              cd src && conda run -n LangC python -m eval.run_eval --round N --seed 42
              결과: tool_calls, answer, elapsed, 중복 수집 → src/docs/eval/round-N.json

  2. ANALYZE — Claude가 round-N.json을 읽고 직접 분석
              - 탈출 모드 발생 원인
              - 도구 반복 호출 원인
              - 답변 품질 미흡한 쿼리 식별
              - 파이프라인/프롬프트/데이터 문제 분류

  3. PROPOSE — 개선 후보 목록에서 최대 3건 선정 (사용자 확인 권장)

  4. APPLY   — 코드/프롬프트/데이터 변경
              변경 파일을 논리 단위로 묶어 git commit (라운드당 최대 3개 커밋):
              ① 코드 변경 (chain.py, tools.py, urls.py 등)
              ② eval 데이터 수정 (queries.py, judge.py 등)
              ③ 문서 (docs/eval/round-{N}.md, score-trend.md, SKILL.md)

  5. VERIFY  — 쿼리셋 재실행 + 회귀(pass→fail) 검사

  6. RECORD  — 라운드 문서 작성 및 커밋
              a. src/docs/eval/round-{N}.json → docs/eval/round-{N}.json 복사
              b. docs/eval/round-{N}.md 작성 (변경·지표·분석·다음 후보 포함)
              c. docs/eval/score-trend.md 갱신
              d. git add docs/eval/ && git commit "docs: eval round-{N} 결과"

쿼리셋 부분 교체 (라운드 완료 후):
  - 잘 답변한 쿼리(탈출 모드 없음 + 중복 0 + 답변 품질 양호)의 절반을 새 쿼리로 교체
  - 나머지 절반(여전히 실패·미흡한 쿼리)은 유지해 회귀 추적 지속
  - 새 쿼리는 아직 커버 안 된 도구나 시나리오를 우선 선택
  - 교체 내역을 round-{N}.md의 "쿼리셋 변경" 섹션에 기록
  - queries.py 직접 수정 (이전 버전은 git 히스토리로 복원 가능)

종료 조건 (아래 중 하나):
  - 사용자가 중단 결정
  - 탈출 모드 0건 AND 중복 호출 0건 AND 주요 답변 품질 이슈 없음
  - 2라운드 연속 유의미한 개선 없음 (수렴 정체)
</RoundWorkflow>

<ImprovementCandidates>
A. 프롬프트 (chain.py::_build_system)
  A1. 도구 결과 있으면 즉시 답변 규칙 (중복 호출·탈출 모드 원인)
  A2. 복합 질문 하위 요구 자체 점검 지시
  A3. 데이터 부재 시 "확인 불가" 표준 응답 유도

B. 파이프라인/제어 로직 (chain.py)
  B1. 빈 답변 가드 — _strip_thinking 후 비면 폴백
  B2. 탈출 모드 조건 완화 — 마지막 라운드 직전에 강제 답변 유도

C. 도구/데이터 (tools.py, urls.py)
  C1. lookup_cnu_url 키워드 미등록 항목 보완
  C2. urls.py 누락 항목 추가 (SW중심사업단, 취업지원본부 등)
  C3. 신규 도구 — 반복 실패 카테고리 발생 시만 검토
</ImprovementCandidates>

<OutputFormat>
docs/eval/round-{N}.md 구조:
  1. 이번 라운드 변경 (최대 3건) — 카테고리, 내용, 파일
  2. 객관 지표 요약 — 탈출 모드 건수, 중복 호출 수, 빈 답변, 평균 응답 시간
  3. 쿼리별 결과 — ID, 유형, answerable, 호출 도구, 탈출 모드, 판정
  4. 근본 원인 분석 (Claude 직접 기입)
  5. 다음 라운드 개선 후보 (우선순위)

추가 누적 파일:
  docs/eval/score-trend.md — 라운드별 탈출 모드·중복·응답 시간 추이
  docs/eval/round-{N}.json — raw 데이터 (tool_calls, answer, elapsed)
</OutputFormat>

<KnownIssues>
- 중복 호출: 도구 결과 수신 후 LLM이 즉시 답변하지 않고 재검색. _build_system 규칙 추가로 해결 예정
- lookup_cnu_url 미등록: SW중심사업단·취업지원본부 등 urls.py 미등재 시 4라운드 반복 실패
- 탈출 모드 답변 품질: 도구 결과 없이 생성한 답변 → hallucination 위험
- eval 저장 경로: run_eval.py가 src/ 기준 상대경로로 저장 (src/docs/eval/) → docs/eval/로 수동 복사 필요
</KnownIssues>
