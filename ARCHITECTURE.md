# 충봇 아키텍처

충남대학교 재학생을 위한 AI 챗봇 시스템입니다.
세 가지 Task로 구성됩니다.

---

## Task 1 — 질문 유형 분류기

사용자 질문을 5개 카테고리로 분류하는 앙상블 모델입니다.

### 라벨 정의

| 라벨 | 카테고리 |
|------|---------|
| 0 | 졸업요건 |
| 1 | 학교공지 |
| 2 | 학사일정 |
| 3 | 식단안내 |
| 4 | 통학/셔틀버스 |

### 모델 구성

| 모델 | 구현 | 특징 |
|------|------|------|
| **TF-IDF** | `sklearn` `FeatureUnion` (char_wb 1-3gram + word 1-2gram) + `LogisticRegression` | CPU, 1초 미만 |
| **Encoder** | `klue/roberta-base` 파인튜닝 | CUDA N, bf16, macro-F1 기준 EarlyStopping |
| **LLM** | `qwen3:14b` via Ollama, few-shot CoT + `/no_think` | 클래스당 2개 예시, JSON 출력 강제 |

### 앙상블

- 각 모델의 클래스별 확률 벡터를 가중합: `w_tfidf·P_tfidf + w_enc·P_enc + w_llm·P_llm`
- 가중치는 valid set macro-F1 기준 격자 탐색(0.1 step)으로 최적화
- 최적 가중치: TF-IDF=0.2, Encoder=0.7, LLM=0.1

### 성능 (valid set)

| 모델 | Accuracy | Macro-F1 |
|------|----------|----------|
| TF-IDF | 0.9786 | 0.9786 |
| Encoder | 0.9810 | 0.9809 |
| **Ensemble** | **0.9822** | **0.9821** |

### 파일 구조

```
src/
  classifier.ipynb      ← 학습·평가 엔트리포인트 (평가 시 실행)
  run_classifier.py     ← 7단계 추론 모듈 (--cuda N, default=1)
model/
  tfidf_model.pkl
  encoder_model/        ← klue/roberta-base 파인튜닝 결과 (checkpoint-138)
  ensemble_weights.json
  llm_cache.json        ← Ollama 응답 hash 캐시
  qwen3_14b_valid_result.csv  ← LLM 결과 CSV 캐시
data/
  train.json  (2,938개) / valid.json (419개)
  test_cls.json         ← 조교 평가용 입력 (841개)
outputs/
  cls_output.json       ← [{question, label}] 평가 제출 파일
```

### 추론 파이프라인 (`run_classifier.py`)

```
1. Encoder load (cuda:N) → predict_proba → GPU 해제
2. TF-IDF predict (CPU)
3. LLM CSV 캐시 확인 → 없으면 Ollama 로드
4. LLM few-shot CoT 분류 (캐시 있으면 건너뜀)
5. LLM 언로드
6. 앙상블 가중치 적용
7. outputs/cls_output.json 저장
```

> LLM 결과는 `model/{model_tag}_{split}_result.csv`로 캐싱되어 Encoder 재학습 후에도 LLM을 다시 돌릴 필요 없음.

---

## Task 2 — 챗봇 모델 및 인터페이스

### 개요

`SingleRoundAgent`가 단일 LLM으로 **2-call** 구조를 운영합니다.
도구 선택과 최종 답변을 별도 call로 분리해 추론 시간을 최소화합니다.

| Call | LLM 바인딩 | 역할 |
|------|-----------|------|
| 1st | `llm.bind_tools(_TOOLS)` | 질문 분석 후 필요한 도구 전부 선택 |
| 2nd | `llm` (no tools) | 도구 결과를 받아 자신 있는 최종 답변 생성 |

### 파이프라인

```mermaid
flowchart TD
    Q["질문"] --> RAG["HybridChromaRetriever\n→ rag_context"]
    RAG --> C1

    C1["Call 1: 도구 선택\n(LLM + tools)\n질문에 필요한 도구를 모두 선택"]
    C1 -->|tool_calls 있음| EX["도구 일괄 실행"]
    C1 -->|tool_calls 없음| C2

    EX --> CHAIN{"lookup_cnu_url\n결과에 URL 포함?"}
    CHAIN -->|Yes| FC["fetch_cnu_page 자동 체인"]
    CHAIN -->|No| C2
    FC --> C2

    C2["Call 2: 최종 답변\n(LLM, no tools)\n수집 결과 기반 자신 있는 답변"]
    C2 --> DONE["답변 반환"]
```

### 설계 원칙

- **단일 LLM**: `ChatOllama` 인스턴스 하나, 바인딩만 다르게 사용
- **자동 체인**: `lookup_cnu_url`이 URL을 반환하면 `fetch_cnu_page`를 자동 실행 — LLM에게 체인 지시 불필요
- **자신감 있는 답변**: Call 2 시스템 프롬프트에서 헤징 표현 금지. 도구 결과가 없어도 충봇으로서 구체적으로 답변
- **탈출 모드 없음**: 별도 fallback 경로 없이 항상 Call 2에서 답변 생성

### 파일 구조

```
src/
  chain.py          ← SingleRoundAgent + run_chain (핵심 에이전트)
  chat_model.py     ← Task 2 배치 추론 (MD5 캐시, test_chat.json → chat_output.json)
  tools.py          ← @tool 데코레이터 도구 10종
  vector_store.py   ← LangChain Chroma 래퍼 + HybridChromaRetriever
  config.py         ← .env 로드 + 환경변수 기반 설정
  data_utils.py     ← enriched.jsonl 파싱, key_facts 관리
  urls.py           ← 충남대 학과·게시판 URL 목록
  server.py         ← FastAPI POST /chat 엔드포인트
  chat_cli.py       ← 대화형 터미널 테스트 클라이언트
chatbot_ui.py       ← FastAPI + SSE UI 서버 (static/index.html 서빙)
static/index.html   ← Web UI (커스텀 HTML/CSS/JS)
chatbot.sh          ← 평가용 실행 스크립트 (Task 2 배치 → Task 3 실시간 → UI)
outputs/
  chat_output.json  ← [{user, model}] 평가 제출 파일
```

---

## Task 3 — 실시간 정보 반영

`src/realtime_model.py`가 `test_realtime.json`을 읽어 `run_chain(use_rag=True)`를 호출합니다.
실시간성은 Task 2의 도구(식단 크롤링, 웹검색, 페이지 스크래핑)로 확보합니다.

```python
# src/realtime_model.py 핵심 흐름
for item in test_realtime.json:
    result = run_chain(item["user"], use_rag=True)
    results.append({"user": ..., "model": result["answer"]})
# → outputs/realtime_output.json
```

---

## RAG 구조 — dual-collection hybrid 검색

`enriched.jsonl`을 두 개의 ChromaDB 컬렉션으로 인덱싱합니다.

| 컬렉션 | 저장 내용 | 용도 |
|--------|----------|------|
| `doc_store` | `clean_text` (본문) | 키워드 직접 매칭 |
| `question_store` | `expected_questions` (예상 질문 3~5개) | 질문 표현 매칭 |

두 결과를 `doc_id` 기준으로 병합해 가장 관련성 높은 문서를 반환합니다.

---

## 도구 목록

`src/chain.py`에 `search_knowledge_base`, 나머지는 `src/tools.py`에 정의됩니다.

| 도구 | 설명 |
|------|------|
| `search_knowledge_base(query, topic)` | ChromaDB 하이브리드 검색. topic으로 범위 한정 가능 |
| `lookup_cnu_url(keyword)` | `urls.py` URL 목록 키워드 검색 → URL 반환 |
| `fetch_cnu_page(url)` | 충남대 홈페이지 HTML 스크래핑 (본문 최대 3000자) |
| `route_time_tool(origin, destination)` | 캠퍼스 내 도보 이동 시간 계산 (haversine × 1.3 ÷ 1.2m/s) |
| `nearby_places_tool(query, location)` | Kakao 로컬 검색, 반경 1.5km 거리순 |
| `web_search_tool(query, search_type)` | Naver 뉴스/웹 검색 |
| `cnu_menu_tool(date_str, meal_type)` | 교내 식당 + 생활관 식단 크롤링 |
| `academic_calendar_tool()` | 충남대 학사일정 조회 (수강신청·개강·방학 등) |
| `cnu_notice_tool()` | 학교 전체 행정·학사 공지사항 최신 목록 |
| `shuttle_bus_tool()` | 셔틀버스·통학버스 정류장 및 시간표 |

> `lookup_cnu_url` → `fetch_cnu_page` 체인은 `SingleRoundAgent`가 자동 처리합니다. LLM은 `lookup_cnu_url`만 선택하면 됩니다.

### cnu_menu_tool 상세

| 소스 | 대상 |
|------|------|
| `mobileadmin.cnu.ac.kr` | 제2·3·4학생회관, 생활과학대학 |
| `dorm.cnu.ac.kr` | 생활관(메인A·메인C) |

- 금주 클램프: 다른 주 날짜 요청 시 이번 주 같은 요일로 자동 보정 (LLM 비노출)
- 알레르기 번호·원산지 정보 제거 후 한국어 메뉴명만 반환

---

## API 스키마

### `POST /chat`

**요청**
```json
{"question": "정문에서 중앙도서관까지 얼마나 걸려?", "top_k": 5, "use_rag": true}
```

**응답**
```json
{
  "answer": "정문에서 중앙도서관까지 도보 약 6분 예상입니다.",
  "sources": [{"title": "...", "url": "..."}],
  "tool_calls": [
    {
      "tool_name": "route_time_tool",
      "tool_args": {"origin": "정문", "destination": "중앙도서관"},
      "result_text": "정문에서 중앙도서관까지 도보 약 6분 예상...",
      "iteration": 1
    }
  ]
}
```

### `GET /health`
```json
{"status": "ok", "model": "qwen3:14b"}
```

---

## 환경변수 (`.env`)

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `LLM_MODEL` | `qwen3:14b` | Ollama 모델 |
| `LLM_NUM_CTX` | `8192` | 컨텍스트 윈도우 |
| `LLM_TEMPERATURE` | `0.2` | 생성 온도 |
| `LLM_TIMEOUT_SECONDS` | `180` | Ollama 요청 타임아웃 |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Ollama 서버 |
| `SERVER_PORT` | `9000` | FastAPI 포트 |
| `AGENT_VERBOSE` | `false` | 도구 선택·답변 로그 출력 |
| `USE_RAG` | `true` | RAG 사전 주입 기본값 |
| `DEFAULT_TOP_K` | `5` | RAG 검색 결과 수 |
| `NAVER_CLIENT_ID` | — | Naver API 키 (web_search_tool) |
| `NAVER_CLIENT_SECRET` | — | Naver API 시크릿 |
| `KAKAO_REST_API_KEY` | — | Kakao API 키 (nearby_places_tool) |
| `CUDA_VISIBLE_DEVICES` | `0` | GPU 번호 |

---

## 실행 방법

```bash
# 1. 환경 설정 (최초 1회)
bash scripts/setup_env.sh

# 2. Ollama 서버 시작 (별도 터미널)
bash scripts/serve_ollama.sh

# 3. 모델 다운로드 (최초 1회)
bash scripts/pull_model.sh

# 4. 데이터 인덱싱 (최초 1회 또는 enriched.jsonl 변경 시)
bash scripts/index.sh

# 5. 챗봇 UI + 출력 생성 (평가용)
bash chatbot.sh
```

---

## 기술 스택

| 구성요소 | 라이브러리 |
|---------|-----------|
| LLM | Ollama (qwen3:14b) via `langchain-ollama` |
| 임베딩 | BAAI/bge-m3 via `langchain-huggingface` |
| 벡터 DB | ChromaDB via `langchain-chroma` |
| 에이전트 | 커스텀 `SingleRoundAgent` (2-call: 도구 선택 → 자신감 있는 답변) |
| UI | FastAPI + SSE + 커스텀 HTML (`chatbot_ui.py` + `static/index.html`) |
| API 서버 | FastAPI + uvicorn |
| 환경 | conda `LangC` (Python 3.11) |
