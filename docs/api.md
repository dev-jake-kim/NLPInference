# 충봇 API 문서

**Base URL**: `http://127.0.0.1:9000`  
**Version**: 2.0.0

---

## GET /health

서버 및 모델 상태를 확인합니다.

### Response

```json
{
  "status": "ok",
  "model": "qwen3:14b"
}
```

### Example

```bash
curl http://127.0.0.1:9000/health
```

---

## POST /chat

질문을 입력하면 RAG 검색과 도구 호출을 거쳐 답변을 반환합니다.

### Request Body

| 필드 | 타입 | 필수 | 기본값 | 설명 |
|------|------|------|--------|------|
| `question` | string | ✅ | — | 질문 (1자 이상) |
| `top_k` | integer | | 5 | RAG 검색 문서 수 (1~20) |
| `use_rag` | boolean | | false | RAG 사전 컨텍스트 주입 여부 |

```json
{
  "question": "정문에서 중앙도서관까지 얼마나 걸려?",
  "top_k": 5,
  "use_rag": false
}
```

### Response Body

| 필드 | 타입 | 설명 |
|------|------|------|
| `answer` | string | LLM이 생성한 최종 답변 |
| `sources` | Source[] | RAG에서 참조된 문서 목록 |
| `reasoning` | string | 추론 과정 (현재 미사용, 빈 문자열) |
| `tool_calls` | ToolCallRecord[] | 에이전트가 실행한 도구 호출 목록 |
| `prompt_tokens` | integer | 입력 토큰 수 (현재 미집계, 0) |
| `completion_tokens` | integer | 출력 토큰 수 (현재 미집계, 0) |
| `ctx_size` | integer | 모델 컨텍스트 윈도우 크기 |

#### Source

| 필드 | 타입 | 설명 |
|------|------|------|
| `title` | string | 문서 제목 |
| `url` | string | 문서 URL |

#### ToolCallRecord

| 필드 | 타입 | 설명 |
|------|------|------|
| `tool_name` | string | 호출된 도구 이름 |
| `tool_args` | object | 도구에 전달된 인자 |
| `result_text` | string | 도구 실행 결과 텍스트 |
| `iteration` | integer | 전체 도구 호출 순서 (1-based) |

### Example

```bash
curl -s http://127.0.0.1:9000/chat \
  -H 'Content-Type: application/json' \
  -d '{"question": "정문에서 중앙도서관까지 얼마나 걸려?"}' \
  | python3 -m json.tool --no-ensure-ascii
```

```json
{
  "answer": "정문에서 중앙도서관까지 도보 약 6분이 소요됩니다 (직선거리 약 337m).",
  "sources": [],
  "reasoning": "",
  "tool_calls": [
    {
      "tool_name": "route_time_tool",
      "tool_args": { "origin": "정문", "destination": "중앙도서관" },
      "result_text": "정문에서 중앙도서관까지 도보 약 6분 예상 (직선거리 약 337m).",
      "iteration": 1
    }
  ],
  "prompt_tokens": 0,
  "completion_tokens": 0,
  "ctx_size": 32768
}
```

---

## 사용 가능한 도구 (tool_calls 참고)

| 도구 이름 | 설명 | 주요 인자 |
|-----------|------|-----------|
| `route_time_tool` | 캠퍼스 내 두 위치 간 도보 이동 시간 계산 | `origin`, `destination` |
| `nearby_places_tool` | 특정 위치 반경 1.5km 내 장소 검색 (Kakao, 거리순) | `query`, `location` |
| `web_search_tool` | Naver 뉴스·웹 검색 | `query`, `search_type` |
| `cnu_menu_tool` | 충남대 학생식당 식단 조회 | `date_str`, `meal_type` |
| `lookup_cnu_url` | 충남대 학과·부서 URL 검색 | `keyword` |
| `fetch_cnu_page` | 충남대 홈페이지 URL 내용 스크래핑 | `url` |
| `search_knowledge_base` | 내부 RAG DB 재검색 | `query` |

---

## 에러 응답

FastAPI 기본 유효성 검사 오류 (HTTP 422):

```json
{
  "detail": [
    {
      "type": "missing",
      "loc": ["body", "question"],
      "msg": "Field required"
    }
  ]
}
```
