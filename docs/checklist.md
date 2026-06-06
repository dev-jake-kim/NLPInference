# 텀프로젝트 요구사항 체크리스트

> 마감: **2026-06-12(금) 밤 12시**  
> 제출: 사이버캠퍼스 (`Termproject_{이름}.zip`)

---

## Task 1 — 질문 유형 분류기 (40점)

| # | 항목 | 상태 | 비고 |
|---|------|------|------|
| 1 | `data/train.json` 학습 데이터 | ✅ | 2,938개 |
| 2 | `data/valid.json` 검증 데이터 | ✅ | 419개 |
| 3 | `src/classifier.ipynb` 구현 | ✅ | `run_classifier.py --cuda 0` 호출 |
| 4 | `data/test_cls.json` 파일 존재 | ✅ | 841개 |
| 5 | `outputs/cls_output.json` 정상 생성 | ✅ | 앙상블(TF-IDF+Encoder+LLM), valid F1=0.9821 |
| 6 | `model/` 저장 | ✅ | `tfidf_model.pkl`, `encoder_model/`, `ensemble_weights.json` |

---

## Task 2 — 챗봇 모델 및 인터페이스 (60점)

| # | 항목 | 상태 | 비고 |
|---|------|------|------|
| 1 | `chatbot_ui.py` UI 구현 | ✅ | FastAPI + SSE + `static/index.html` |
| 2 | `chatbot.sh` 실행 스크립트 | ✅ | plain python (conda 없음, Colab 호환) |
| 3 | Chat Interface 형식 (대화 흐름) | ✅ | 커스텀 HTML/CSS 버블 UI + 스트리밍 |
| 4 | 질문 맥락에 알맞은 응답 | ✅ | SingleRoundAgent + RAG + 도구 10종 |
| 5 | `data/test_chat.json` 파일 존재 | ✅ | 100개 |
| 6 | `outputs/chat_output.json` 정상 생성 | ✅ | `src/chat_model.py` MD5 캐시 |

---

## Task 3 — 실시간 정보 반영 (30점, Optional)

| # | 항목 | 상태 | 비고 |
|---|------|------|------|
| 1 | `src/realtime_model.py` 구현 | ✅ | `test_realtime.json` → `realtime_output.json` |
| 2 | `data/test_realtime.json` 파일 존재 | ✅ | |
| 3 | `outputs/realtime_output.json` 정상 생성 | ✅ | |
| 4 | 실시간 데이터 동기화 | ✅ | `cnu_menu_tool`, `cnu_notice_tool`, `fetch_cnu_page`, `web_search_tool` |

---

## 제출 요건

| # | 항목 | 상태 | 비고 |
|---|------|------|------|
| 1 | `requirements.txt` | ✅ | |
| 2 | `README.md` | ✅ | |
| 3 | UI 작동 영상 (2분 내외) | ❌ | 미촬영 |
| 4 | 발표 자료 (5분 내외) | ❌ | 미작성 |
| 5 | 디렉토리 구조 준수 | ✅ | `realtime_model.py` → `src/` 확인 완료 |

---

## 실행 흐름 검증

| # | 항목 | 상태 |
|---|------|------|
| 1 | `src/classifier.ipynb` 실행 → `outputs/cls_output.json` 생성 | ✅ LLM CSV 캐시로 빠르게 완료 |
| 2 | `chatbot.sh` 실행 → `outputs/chat_output.json` + `realtime_output.json` 생성 | ⚠️ 전체 흐름 재검증 필요 |
| 3 | `chatbot.sh` 실행 → UI (`http://0.0.0.0:7860`) 정상 구동 | ⚠️ 로컬 테스트 필요 |

---

## 우선순위 요약

| 우선순위 | 작업 |
|---------|------|
| 🔴 즉시 | `chatbot.sh` 전체 실행 흐름 로컬 검증 |
| 🟡 이후 | UI 작동 영상 촬영 (2분, `http://localhost:7860`) |
| 🟢 마감 전 | 발표 자료 작성 (5분, 구현 방법 + 챗 인터페이스 동작) |
