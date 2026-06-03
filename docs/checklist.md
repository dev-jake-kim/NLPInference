# 텀프로젝트 요구사항 체크리스트

> 마감: **2026-06-12(금) 밤 12시**  
> 제출: 사이버캠퍼스 (`Termproject_{이름}.zip`)

---

## Task 1 — 질문 유형 분류기 (40점)

| # | 항목 | 상태 | 비고 |
|---|------|------|------|
| 1 | `data/train.json` 학습 데이터 구축 | ❌ | 현재 빈 배열 `[]` |
| 2 | `data/valid.json` 검증 데이터 구축 | ❌ | 현재 빈 배열 `[]` |
| 3 | `src/classifier.ipynb` 구현 | ❌ | 파일 없음 |
| 4 | `data/test_cls.json` 파일 존재 | ✅ | |
| 5 | `outputs/cls_output.json` 정상 생성 | ❌ | 파일은 있으나 학습 데이터 없어 미검증 |
| 6 | `model/model.bin` 저장 | ❌ | model/ 디렉토리 비어있음 |

---

## Task 2 — 챗봇 모델 및 인터페이스 (60점)

| # | 항목 | 상태 | 비고 |
|---|------|------|------|
| 1 | `chatbot_ui.py` UI 구현 | ✅ | Gradio 듀얼 모드 (사용자/디버그) |
| 2 | `chatbot.sh` 실행 스크립트 | ✅ | conda LangC 환경 사용 |
| 3 | Chat Interface 형식 (대화 흐름) | ✅ | 버블 UI + 스트리밍 |
| 4 | 질문 맥락에 알맞은 응답 | ✅ | RoundBasedAgent + RAG + 7개 도구 |
| 5 | `data/test_chat.json` 파일 존재 | ✅ | |
| 6 | `outputs/chat_output.json` 정상 생성 | ✅ | |

---

## Task 3 — 실시간 정보 반영 (30점, Optional)

| # | 항목 | 상태 | 비고 |
|---|------|------|------|
| 1 | `src/realtime_model.py` 구현 | ✅ | test_realtime.json → realtime_output.json |
| 2 | `data/test_realtime.json` 파일 존재 | ✅ | |
| 3 | `outputs/realtime_output.json` 정상 생성 | ✅ | |
| 4 | 실시간 데이터 동기화 (크롤링/RAG) | ✅ | cnu_menu_tool, fetch_cnu_page 등 |

---

## 제출 요건

| # | 항목 | 상태 | 비고 |
|---|------|------|------|
| 1 | `requirements.txt` | ✅ | |
| 2 | `README.md` | ✅ | |
| 3 | UI 작동 영상 (2분 내외) | ❌ | 미촬영 |
| 4 | 발표 자료 (5분 내외) | ❌ | 미작성 |
| 5 | 디렉토리 구조 준수 | ⚠️ | `realtime_model.py` 위치 확인 필요 (루트 vs `src/`) |

---

## 실행 흐름 검증

| # | 항목 | 상태 |
|---|------|------|
| 1 | `src/classifier.ipynb` 실행 → `outputs/cls_output.json` 생성 | ❌ |
| 2 | `chatbot.sh` 실행 → `outputs/chat_output.json` + `realtime_output.json` 생성 | ⚠️ 미검증 |
| 3 | `chatbot.sh` 실행 → UI (`http://0.0.0.0:7860`) 정상 구동 | ⚠️ 미검증 |

---

## 우선순위 요약

| 우선순위 | 작업 |
|---------|------|
| 🔴 즉시 | `data/train.json` / `valid.json` 학습 데이터 생성 |
| 🔴 즉시 | `src/classifier.ipynb` 구현 및 `model.bin` 저장 |
| 🟡 이후 | `chatbot.sh` 전체 실행 흐름 검증 |
| 🟡 이후 | UI 작동 영상 촬영 |
| 🟢 마감 전 | 발표 자료 작성 |
