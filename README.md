# Termproject_충봇 — 충남대학교 AI 챗봇

충남대학교 재학생을 위한 AI 챗봇 시스템

## 실행 방법

### Task 1 — 질문 유형 분류기
```bash
# src/classifier.ipynb 실행 (Jupyter)
jupyter notebook src/classifier.ipynb
# → outputs/cls_output.json 생성
```

### Task 2 & 3 — 챗봇 + UI + 실시간 정보
```bash
bash chatbot.sh
# → outputs/chat_output.json 생성
# → outputs/realtime_output.json 생성
# → UI 실행 (http://localhost:7860)
```

## 폴더 구조

```
Termproject_충봇/
├── data/               # 평가 데이터
│   ├── train.json
│   ├── valid.json
│   ├── test_cls.json
│   ├── test_chat.json
│   └── test_realtime.json
├── src/
│   └── classifier.ipynb  # Task 1: 질문 유형 분류기
├── model/
│   └── model.bin          # 학습된 분류기 모델
├── outputs/               # 결과 JSON
│   ├── cls_output.json
│   ├── chat_output.json
│   └── realtime_output.json
├── chatbot_ui.py          # Task 2: 챗봇 UI
├── chatbot.sh             # 실행 스크립트
├── realtime_model.py      # Task 3: 실시간 정보 반영
├── chain.py               # RoundBasedAgent (LLM 추론)
├── tools.py               # 도구 (식단, 경로, 검색 등)
└── requirements.txt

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

- Python 3.10.12
- torch 2.5.1
