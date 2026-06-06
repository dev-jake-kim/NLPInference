# Termproject_충봇 — 충남대학교 AI 챗봇

충남대학교 재학생을 위한 AI 챗봇 시스템

## 실행 방법

### Task 1 — 질문 유형 분류기
```bash
# src/classifier.ipynb 실행 (Jupyter 또는 Colab)
jupyter notebook src/classifier.ipynb
# → outputs/cls_output.json 생성
```

### Task 2 & 3 — 챗봇 배치 추론 + 실시간 추론 + UI
```bash
bash chatbot.sh
# → outputs/chat_output.json 생성  (Task 2)
# → outputs/realtime_output.json 생성  (Task 3)
# → UI 실행  http://localhost:7860
```

## 폴더 구조

```
Termproject_충봇/
├── data/
│   ├── train.json            # 학습 데이터 (2,938개)
│   ├── valid.json            # 검증 데이터 (419개)
│   ├── test_cls.json         # Task 1 평가 입력 (841개)
│   ├── test_chat.json        # Task 2 평가 입력 (100개)
│   └── test_realtime.json    # Task 3 평가 입력
├── src/
│   ├── classifier.ipynb      # Task 1 엔트리포인트 (평가 시 실행)
│   ├── run_classifier.py     # Task 1 추론 모듈
│   ├── chat_model.py         # Task 2 배치 추론 (MD5 캐시)
│   ├── realtime_model.py     # Task 3 실시간 추론
│   ├── chain.py              # SingleRoundAgent (LLM 2-call 에이전트)
│   ├── tools.py              # 도구 10종
│   ├── vector_store.py       # ChromaDB 하이브리드 검색
│   ├── config.py             # 환경변수 설정
│   ├── data_utils.py         # enriched.jsonl 파싱
│   ├── urls.py               # 충남대 URL 목록
│   └── server.py             # FastAPI POST /chat
├── model/
│   ├── tfidf_model.pkl
│   ├── encoder_model/        # klue/roberta-base 파인튜닝
│   ├── ensemble_weights.json
│   ├── llm_cache.json        # Task 1 LLM 결과 캐시
│   └── chat_cache.json       # Task 2 답변 캐시
├── outputs/
│   ├── cls_output.json       # Task 1 제출 결과
│   ├── chat_output.json      # Task 2 제출 결과
│   └── realtime_output.json  # Task 3 제출 결과
├── static/
│   └── index.html            # Web UI
├── chatbot_ui.py             # FastAPI + SSE UI 서버
├── chatbot.sh                # Task 2+3 실행 스크립트
├── enriched.jsonl            # RAG 문서 DB
├── requirements.txt
└── README.md
```

## 질문 유형 분류 클래스

| Label | 유형 |
|-------|------|
| 0 | 졸업요건 |
| 1 | 학교 공지사항 |
| 2 | 학사일정 |
| 3 | 식단 안내 |
| 4 | 통학/셔틀 버스 |

## 환경

- Python 3.11 (conda `LangC`)
- torch 2.5.1
- Ollama (`qwen3:14b`)
