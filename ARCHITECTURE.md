# 충봇 — LangChain 기반 RAG + Tool-Augmented QA 서버

충남대학교 공식 정보를 기반으로 질의응답하는 챗봇 서버입니다.
LangChain AgentExecutor를 사용해 RAG 검색과 외부 도구 호출을 통합합니다.

---

## 파일 구성

| 파일 | 역할 |
|------|------|
| `config.py` | `.env` 로드 + 환경변수 기반 설정 |
| `data_utils.py` | `enriched.jsonl` 파싱, 메타데이터/key_facts 관리 |
| `tools.py` | `@tool` 데코레이터 도구 7종 |
| `urls.py` | 충남대 학과·게시판 URL 목록 |
| `vector_store.py` | LangChain Chroma 래퍼 + HybridChromaRetriever |
| `indexer.py` | `enriched.jsonl` → ChromaDB 인덱싱 |
| `chain.py` | AgentExecutor + RAG chain (`run_chain`) |
| `server.py` | FastAPI `POST /chat` 엔드포인트 |
| `chat_cli.py` | 대화형 터미널 테스트 클라이언트 |

---

## 파이프라인

```mermaid
flowchart TD
    A["POST /chat\n{question, top_k, use_rag}"] --> B{use_rag?}

    B -- true --> C["HybridChromaRetriever"]
    B -- false --> E

    C --> C1["doc_store\nclean_text 임베딩 검색"]
    C --> C2["question_store\nexpected_questions 검색\n→ doc_id로 원본 fetch"]
    C1 & C2 --> D["doc_id 기준 병합\nscore 순 top_k Documents"]
    D --> E["_format_context(docs)\n→ 참고 자료 텍스트"]

    E --> F["AgentExecutor\nChatOllama qwen3:14b"]

    F -->|도구 필요 판단| G["도구 호출"]
    G --> G1["search_knowledge_base\nRAG 재검색"]
    G --> G2["lookup_cnu_url\n학과 URL 조회"]
    G --> G3["fetch_cnu_page\n페이지 스크래핑"]
    G --> G4["route_time_tool\n캠퍼스 이동시간"]
    G --> G5["nearby_places_tool\nNaver 주변 장소"]
    G --> G6["web_search_tool\nNaver 뉴스/웹"]
    G --> G7["cnu_menu_tool\n교내 식단"]

    G1 & G2 & G3 & G4 & G5 & G6 & G7 --> F
    F -->|충분히 답변 가능| H["최종 답변 생성"]
    H --> I["ChatResponse\n{answer, sources, tool_calls}"]
```

---

## 실행 흐름 (런타임 시퀀스)

```mermaid
sequenceDiagram
    actor Client
    participant Server as FastAPI Server
    participant chain as run_chain
    participant Retriever as HybridChromaRetriever
    participant ChromaDB
    participant Executor as AgentExecutor
    participant LLM as ChatOllama<br/>(qwen3:14b)
    participant Tool as Tools

    Client->>Server: POST /chat<br/>{question, top_k, use_rag}

    alt use_rag = true
        Server->>chain: run_chain(question, top_k, use_rag=true)
        chain->>Retriever: invoke(question)
        par doc_store 검색
            Retriever->>ChromaDB: similarity_search(question, doc_store)
            ChromaDB-->>Retriever: docs[]
        and question_store 검색
            Retriever->>ChromaDB: similarity_search(question, question_store)
            ChromaDB-->>Retriever: q_docs[] + doc_ids
            Retriever->>ChromaDB: get(ids=doc_ids, doc_store)
            ChromaDB-->>Retriever: docs[]
        end
        Retriever-->>chain: top_k Documents (doc_id 기준 병합)
        chain->>chain: _format_context(docs) → context 텍스트
    else use_rag = false
        Server->>chain: run_chain(question, use_rag=false)
        chain->>chain: context = "(RAG 비활성화)"
    end

    chain->>Executor: invoke({input, context})

    loop AgentExecutor 반복 (max_iterations ≤ 5)
        Executor->>LLM: ChatPromptTemplate<br/>{today, context, input, scratchpad}
        LLM-->>Executor: AIMessage

        alt 도구 호출 결정
            Executor->>Tool: tool_name(tool_args)
            Note over Tool: route_time_tool / nearby_places_tool<br/>web_search_tool / cnu_menu_tool<br/>lookup_cnu_url / fetch_cnu_page<br/>search_knowledge_base
            Tool-->>Executor: 결과 (str)
            Executor->>Executor: intermediate_steps 기록
        else 최종 답변 확정
            Executor-->>chain: {output, intermediate_steps}
        end
    end

    chain->>chain: _strip_thinking(output)<br/>_extract_sources(docs)<br/>_extract_tool_calls(steps)
    chain-->>Server: {answer, sources, tool_calls}
    Server-->>Client: ChatResponse<br/>{answer, sources, tool_calls, ctx_size}
```

---

## RAG 구조 — dual-collection hybrid 검색

`enriched.jsonl`을 두 개의 ChromaDB 컬렉션으로 인덱싱합니다.

| 컬렉션 | 저장 내용 | 용도 |
|--------|----------|------|
| `doc_store` | `clean_text` (본문) | 키워드 직접 매칭 |
| `question_store` | `expected_questions` (예상 질문 3~5개) | 질문 표현 매칭 |

사용자 질문이 "2026년 장학금 신청 기간?" 이면:
- `doc_store`: "2026년 국가장학금"이 포함된 본문 검색
- `question_store`: "장학금 신청 기간은 언제인가요?" 같은 예상 질문 검색

두 결과를 `doc_id` 기준으로 병합해 가장 관련성 높은 문서를 반환합니다.

---

## 도구 목록

### `search_knowledge_base(query)`
- 초기 RAG 결과가 부족할 때 LLM이 다른 키워드로 재검색
- `HybridChromaRetriever`를 직접 호출, top_k=3

### `lookup_cnu_url(keyword)`
- `urls.py`의 학과·부서·게시판 목록에서 키워드로 URL 검색
- 예: "컴퓨터인공지능학부_notice" → 공지 게시판 URL 반환

### `fetch_cnu_page(url)`
- 학과 홈페이지 URL에 직접 접근해 텍스트 내용 추출
- `lookup_cnu_url`과 함께 사용해 실시간 공지 조회

### `route_time_tool(origin, destination)`
- 충남대 캠퍼스 내 도보 이동 시간 계산
- 16개 주요 위치 하드코딩 + Naver Local Search API 폴백
- haversine 직선거리 × 굴곡 보정 1.3 ÷ 도보속도 1.2m/s

### `nearby_places_tool(query, location)`
- Naver Local Search API로 주변 장소 검색
- 맛집, 카페, 편의점 등 질문에 사용

### `web_search_tool(query, search_type)`
- Naver 뉴스(`news`) 또는 웹(`web`) 검색
- 실시간 정보, 날씨, 최신 행사 등에 사용

### `cnu_menu_tool(date_str, meal_type)`
- `mobileadmin.cnu.ac.kr` HTML 파싱으로 교내 식단 조회
- 날짜 생략 시 오늘, 식사 유형 생략 시 전체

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
  "reasoning": "",
  "tool_calls": [
    {
      "tool_name": "route_time_tool",
      "tool_args": {"origin": "정문", "destination": "중앙도서관"},
      "result_text": "정문에서 중앙도서관까지 도보 약 6분 예상...",
      "iteration": 1
    }
  ],
  "prompt_tokens": 0,
  "completion_tokens": 0,
  "ctx_size": 8192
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
| `CUDA_VISIBLE_DEVICES` | `0` | GPU 번호 (0 또는 1) |
| `LLM_MODEL` | `qwen3:14b` | Ollama 모델 |
| `LLM_NUM_CTX` | `8192` | 컨텍스트 윈도우 |
| `LLM_TEMPERATURE` | `0.2` | 생성 온도 |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Ollama 서버 |
| `SERVER_PORT` | `9000` | FastAPI 포트 |
| `AGENT_MAX_ITERATIONS` | `5` | 도구 호출 최대 횟수 |
| `AGENT_VERBOSE` | `false` | AgentExecutor 로그 출력 |
| `NAVER_CLIENT_ID` | — | Naver API 키 |
| `NAVER_CLIENT_SECRET` | — | Naver API 시크릿 |
| `DEFAULT_TOP_K` | `5` | RAG 검색 결과 수 |
| `USE_RAG` | `true` | RAG 사전 주입 기본값 (false = 도구 전용) |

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

# 5. API 서버 시작
bash scripts/run_server.sh

# 6. 대화형 테스트
conda run -n LangC python chat_cli.py
```

---

## 기술 스택

| 구성요소 | 라이브러리 |
|---------|-----------|
| LLM | Ollama (qwen3:14b) via `langchain-ollama` |
| 임베딩 | BAAI/bge-m3 via `langchain-huggingface` + `sentence-transformers` |
| 벡터 DB | ChromaDB via `langchain-chroma` |
| 에이전트 | LangChain `create_tool_calling_agent` + `AgentExecutor` |
| API 서버 | FastAPI + uvicorn |
| 환경 | conda `LangC` (Python 3.11) |
