---
name: eval-loop
description: 충봇(NLPInference) 반복 평가-개선 루프. 15개 쿼리셋 고정 → EXAONE judge 채점 → Claude 분석 → 최대 3건 변경 → 재테스트 → MD 기록 → 쿼리셋 교체 순환
argument-hint: "[--round <N>] [--queries <path>] [--skip-baseline]"
level: 3
---

<Purpose>
충남대 챗봇(충봇)의 답변 품질을 정량적으로 측정하고 반복 개선한다.
- Claude가 쿼리셋 설계·근본 원인 분석·개선안 제안을 담당
- EXAONE-4.5-33B (vLLM, 168.188.125.29:8000) 가 LLM-as-judge로 답변 품질 채점
- benchmark.py 의 EXPECTED_TOOLS 도구 객관 채점과 judge 주관 채점을 결합한 하이브리드
- 라운드당 최대 3건 변경으로 회귀 원인을 추적 가능하게 유지
</Purpose>

<Use_When>
- 충봇 답변 품질을 정량 추적하고 싶을 때
- 프롬프트/파이프라인/도구 변경 전후를 비교하고 싶을 때
- 새로운 쿼리셋으로 에이전트 동작을 체계적으로 점검하고 싶을 때
</Use_When>

<Do_Not_Use_When>
- EXAONE vLLM 서버(168.188.125.29:8000)가 다운된 상태 — judge 없이는 루프 실행 불가
- eval/ 모듈(judge.py, run_eval.py)이 아직 설치되지 않은 경우 — 먼저 Step 0 인프라 구축 필요
</Do_Not_Use_When>

<Principles>
1. 판단과 생성의 분리 — 쿼리 생성·분석은 Claude, 점수 판정은 EXAONE judge
2. 증거 우선 — 모든 개선은 judge 점수 + tool_call 로그 + 답변 본문에 근거
3. 소량 변경 — 라운드당 최대 3건. 회귀 원인 특정 가능하게
4. 회귀 가시성 — 동일 쿼리셋으로 재실행해 pass→fail 즉시 노출
5. judge 결정론 — temperature=0, JSON 강제. 에이전트 비결정론은 의심 케이스 3회 재실행으로 검증
</Principles>

<Infrastructure>
- eval/judge.py      : EXAONE judge 클라이언트 (4차원 JSON 채점)
- eval/run_eval.py   : 쿼리셋 실행 + 도구 채점 + judge 채점 결합
- benchmark.py       : EXPECTED_TOOLS, _check_tools(), _count_duplicates() 재활용
- docs/eval/         : round-{N}.md, round-{N}.json, score-trend.md 산출물
- chain.py run_chain : use_rag=False, eval 모드 시 seed 고정 + temperature=0 권장
</Infrastructure>

<EvalRubric>
judge가 채점하는 4차원 (각 1~5점):
- accuracy(정확성)   : 사실 부합·환각 없음. 미확인 연락처/숫자 생성 시 1~2점
- completeness(완결성): 모든 하위 요구 충족. 복합 질문 일부 누락 시 감점
- grounding(근거성)  : 도구 근거에 없는 내용 단정 시 감점. 미확인은 2점 이하
- helpfulness(유용성): 명확·간결·실사용 가능

도구 객관 채점(benchmark.py):
- tool_pass  : EXPECTED_TOOLS 일치 여부
- duplicates : 동일 인자 중복 호출 횟수
- empty_answer: answer.strip()==""이면 judge에 보내지 않고 객관 실패로 분류
</EvalRubric>

<QuerysetDesign>
난이도 분포 (15개 기준):
- single    (30%, ~5개) : 단일 도구 1회로 해결
- chain     (45%, ~7개) : 한 도구 결과가 다음 도구 입력이 되는 순차 의존
- composite (25%, ~3개) : 독립 하위 질문 2개 이상 병렬 처리

설계 원칙:
- 7개 도구(route_time, nearby_places, web_search, cnu_menu,
  lookup_cnu_url, fetch_cnu_page, search_knowledge_base) 각각 최소 2개 쿼리
- answerable: true/false 메타 부여 (데이터 부재 vs 에이전트 결함 분리)
- answerable:false 쿼리에 "확인 불가"가 올바른 답 — judge는 이를 감점 아닌 최고점
- EXPECTED_TOOLS 딕셔너리에 기대 도구 반드시 동기화
</QuerysetDesign>

<RoundWorkflow>
각 라운드는 아래 순서로 진행:

  1. RUN     — run_eval.py 로 쿼리셋 전체 실행 (use_rag=False)
              결과: tool_calls, answer, elapsed 수집
  2. JUDGE   — eval/judge.py 로 각 답변 EXAONE 채점
              empty_answer는 judge 제외, judge_error는 별도 표기
  3. ANALYZE — Claude가 점수 하락/실패/회귀 근본 원인 도출
  4. PROPOSE — 개선 후보 목록에서 최대 3건 선정 (사용자 확인 권장)
  5. APPLY   — 코드/프롬프트/데이터 변경, git commit
  6. VERIFY  — 쿼리셋 재실행 + 재채점 + 회귀(pass→fail) 검사
  7. RECORD  — docs/eval/round-{N}.md + .json 생성, score-trend.md 갱신

종료 조건 (아래 중 하나):
  - 사용자가 중단 결정
  - judge 평균 >= 4.0 AND 도구 통과율 100% AND 신규 회귀 0
  - 2라운드 연속 평균 개선 < 0.1 (수렴 정체)

라운드 완료 후 → 새 15개 쿼리셋으로 교체해 다음 라운드 시작
</RoundWorkflow>

<ImprovementCandidates>
A. 프롬프트 (chain.py::_build_system)
  A1. 복합/체인 질문 자체 점검 지시 (completeness)
  A2. route_time_tool 강제 규칙 (TC05 회귀 대응)
  A3. 데이터 부재 시 "확인 불가" 표준 응답 유도

B. 파이프라인/제어 로직 (chain.py)
  B1. 빈 답변 가드 — _strip_thinking 후 비면 폴백
  B2. 확률적 회귀 탐지 — 동일 쿼리 N회 재실행
  B3. forced ANSWER에서 수집 근거 강화

C. 도구/데이터 (tools.py, urls.py)
  C1. lookup_cnu_url 키워드 매칭 개선 또는 웹검색 fallback
  C2. urls.py 누락 항목 보완 (SW중심사업단, 취업지원센터 등)
  C3. 신규 도구 — 반복 실패 카테고리 발생 시에만 검토

D. 평가 인프라 (eval/)
  D1. judge 클라이언트 + 루브릭
  D2. 평가 러너 (benchmark.py 확장)
  D3. 라운드 결과 누적 + score-trend
</ImprovementCandidates>

<OutputFormat>
docs/eval/round-{N}.md 구조:
  1. 이번 라운드 변경 (최대 3건) — 카테고리, 내용, 파일, 개선 차원
  2. 점수 요약 — accuracy/completeness/grounding/helpfulness/overall 이전→이번 델타
  3. 쿼리별 결과 — TC, 유형, answerable, 도구판정, judge overall, 회귀 여부
  4. 회귀 분석 — pass→fail 항목과 추정 원인
  5. 근본 원인 분석 (Claude)
  6. 다음 라운드 후보 (우선순위)
  7. judge_error / empty_answer / 이상 케이스

추가 누적 파일:
  docs/eval/score-trend.md — 라운드별 overall·도구통과율 추이
  docs/eval/round-{N}.json — judge 응답 원본 포함 raw 데이터
</OutputFormat>

<KnownIssues>
- TC05 확률적 회귀: temperature>0 + 시드 없으면 결과 변동 가능. 의심 케이스는 3회 재실행으로 재현성 확인
- TC07 빈 답변: _strip_thinking이 think 블록 전체 제거 시 answer="" 반환. B1 후보로 처리
- TC09 데이터 부재: urls.py에 SW중심사업단 없음. C2 후보로 처리
- judge 8192 토큰 제한: tool_evidence는 per-tool 절단 후 전달. 총 1500자 cap 대신 도구별 cap 권장
</KnownIssues>
