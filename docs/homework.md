# Term Project: Campus ChatBot
충남대학교 지능소프트웨어연구실

---

## TERM PROJECT – CampusChatBot

### 주제
충남대학교 재학생들을 위한 AI 챗봇 구축

### Tasks

**1. 질문 유형 분류기 구현 (Question Classification)**

사용자의 질의를 아래의 카테고리 중 하나로 분류:
- 졸업요건 – 졸업학점, 전공/교양 졸업 요건 등
- 학교 공지사항 – 학교/학과 공지사항
- 학사일정 – 수강 신청/정정 기간, 학기 일정 등
- 식단 안내 – 교내 식당의 주간/일일 시간표
- 통학/셔틀 버스 – 버스 시간표, 정류장 위치, 운행 여부 등

**2. 챗봇 모델 및 인터페이스 구현 (Chat Model & UI)**

각 질문 유형에 따라 적절한 정보를 제공하는 챗봇 모델 및 UI 구축

**3. (Optional) 실시간 정보 반영**

통학/셔틀 버스, 식단 안내, 공지사항 등 실시간 업데이트가 필요한 정보에 대해 정보 동기화 기능 추가

---

## 구현 방법

1. **데이터셋 구축:**  
   학사 관련 데이터를 직접 수집하고 다음과 같은 카테고리로 분류하여 라벨링된 데이터셋 구축  
   - 졸업요건, 학교 공지사항, 학사일정, 식단 안내, 통학/셔틀 버스

2. **질문 유형 분류기:**  
   입력된 질문을 5개의 카테고리 중 하나로 분류

3. **챗봇 모델:**  
   분류 결과 및 질문 내용을 기반으로 적절한 응답 생성하는 Generative Model

4. **UI 구현:**  
   웹 기반 인터페이스  
   - 기능: 질문 입력, 응답 출력, 대화 흐름 표시

5. **(optional) 실시간 정보 반영:**  
   RAG, Crawling 등을 활용하여 최신 정보를 반영한 응답 제공

---

## 평가방법

1. **질문 유형 분류기 성능평가**  
   평가 데이터셋을 통해 분류기의 정확도 평가

2. **시스템 구현 완성도 평가**  
   응답의 정확도보다는, 챗봇 형태의 구현 및 동작 여부 평가

3. **실시간성 반영 평가**  
   실시간 데이터를 응답에 반영하는지 평가

> **[방향 변경]** 평가 기준이 사실 정확성(fact accuracy)에서 **응답의 논리적 타당성**으로 변경됨.
> 답변 내용이 실제와 일치하지 않아도 되며, 질문 맥락에 맞고 말이 되는 답변을 생성하는 것이 중요.

---

## Tasks 배점

| 구분 | 내용 | 배점 |
|------|------|------|
| Basic | 질문 유형 분류기 (Question Classification) | 40점 |
| Basic | 챗봇 모델 및 인터페이스 구현 (Chat Model & UI) | 60점 |
| Optional | 실시간 정보 반영 | 30점 |

---

## Task 1: 질문 유형 분류기 (Question Classification)

- **정량 평가:** F1 Score - 사용자의 질의를 5개의 카테고리 중 하나로 분류
- **제출:** 테스트셋에 대한 모델의 예측 결과를 JSON 파일로 제출

### 평가 흐름
```
TA → [Multi Questions] → Cls Model → Evaluation
```

---

## Basic | 파일명

```
classifier_{이름}.ipynb
```

---

## Basic | 학습 데이터 예시

### train / valid.json 파일

**출력 라벨 준수:**
- 졸업요건: `0`
- 학교 공지사항: `1`
- 학사일정: `2`
- 식단 안내: `3`
- 통학/셔틀 버스: `4`

> Valid 데이터 미제공

### train.json 예시

```json
[
  {
    "question": "졸업까지 몇 학점을 들어야 하나요?",
    "label": 0
  },
  {
    "question": "이번 학기 수강신청은 언제 시작하나요?",
    "label": 2
  },
  {
    "question": "오늘 학식 뭐 나와요?",
    "label": 3
  },
  {
    "question": "다음주에 셔틀버스는 정상 운행하나요?",
    "label": 4
  },
  {
    "question": "이번에 올라온 공지사항 어디서 볼 수 있어요?",
    "label": 1
  }
]
```

---

## Basic | 테스트 예시 (Task 1)

### test_cls.json 파일
- 평가 데이터 (조교 평가로만 사용)
- `/data/test_cls.json` 파일에 대해 작동하도록 코드 작성

### test_cls.json 예시

```json
[
  {
    "question": "졸업까지 몇 학점을 들어야 하나요?"
  },
  {
    "question": "이번 학기 수강신청은 언제 시작하나요?"
  },
  {
    "question": "오늘 학식 뭐 나와요?"
  },
  {
    "question": "다음주에 셔틀버스는 정상 운행하나요?"
  },
  {
    "question": "이번에 올라온 공지사항 어디서 볼 수 있어요?"
  }
]
```

---

## Basic | system (Task 1 출력)

### cls_output.json
- `question`: 질문 (JSON 파일)
- `label`: 질문에 맞는 문제유형(라벨) 생성
- 코드 실행 시 `/outputs` 폴더 아래에 다음과 같은 구조의 JSON 파일 생성

### cls_output.json 예시

```json
[
  {
    "question": "졸업까지 몇 학점을 들어야 하나요?",
    "label": 0
  },
  {
    "question": "이번 학기 수강신청은 언제 시작하나요?",
    "label": 1
  },
  {
    "question": "이번에 올라온 공지사항 어디서 볼 수 있어요?",
    "label": 1
  }
]
```

### 파일 구조
```
data/
  test_chat.json
  test_cls.json
  train.json
  valid.json
outputs/
  chat_output.json
  cls_output.json      ← 여기에 생성
```

---

## Task 2: 챗봇 모델 및 인터페이스 구현 (Chat Model & UI)

**정성 평가:**
- UI 구동 여부: 10점
- Chat Interface 형식 구현 여부: 10점
- 질문의 맥락에 알맞은 응답: 40점

### UI
- 사용자가 직접 질문을 입력하고 응답을 확인할 수 있는 UI 제공
- 영상으로 평가

### Chat Model
- UI 없이, 테스트셋에 대한 모델의 예측 결과를 JSON 파일로 제출

### 평가 흐름
```
TA → [Launch]          → Chat UI    →
                                       Evaluation
TA → [Multi Questions] → Chat Model →
```

---

## Basic | 테스트 예시 (Task 2)

### test_chat.json 파일
- 평가 데이터 (조교 평가로만 사용)
- `/data/test_chat.json` 파일에 대해 작동하도록 코드 작성

### test_chat.json 예시

```json
[
  {
    "user": "졸업까지 몇 학점을 들어야 하나요?"
  },
  {
    "user": "이번 학기 수강신청은 언제 시작하나요?"
  },
  {
    "user": "오늘 학식 뭐 나와요?"
  },
  {
    "user": "다음주에 셔틀버스는 정상 운행하나요?"
  },
  {
    "user": "이번에 올라온 공지사항 어디서 볼 수 있어요?"
  }
]
```

---

## Basic | system (Task 2 출력)

### chat_output.json
- `user`: 질문 (JSON 파일)
- `model`: 질문에 맞는 챗봇의 응답 생성
- 코드 실행 시 `/outputs` 폴더 아래에 다음과 같은 구조의 JSON 파일 생성

### chat_output.json 예시

```json
[
  {
    "user": "졸업까지 몇 학점을 들어야 하나요?",
    "model": "졸업 요건은 전공에 따라 다르지만, 일반적으로 총 130학점 이상 이수해야 졸업할 수 있습니다."
  },
  {
    "user": "이번 학기 수강신청은 언제 시작하나요?",
    "model": "이번 학기 수강신청은 8월 7일(수) 오전 10시부터 시작됩니다."
  },
  {
    "user": "오늘 학식 뭐 나와요?",
    "model": "오늘 점심은 제육볶음, 계란국, 나물무침, 깍두기가 제공됩니다."
  },
  {
    "user": "다음주에 셔틀버스는 정상 운행하나요?",
    "model": "다음 주 셔틀버스는 정상 운행될 예정입니다."
  },
  {
    "user": "이번에 올라온 공지사항 어디서 볼 수 있어요?",
    "model": "학교 홈페이지 > 공지사항 게시판에서 확인하실 수 있습니다."
  }
]
```

### 파일 구조
```
data/
  test_chat.json
  test_cls.json
  train.json
  valid.json
outputs/
  chat_output.json     ← 여기에 생성
  cls_output.json
```

---

## Task 3: 실시간 정보 반영 (Optional)

**정성 평가:** 실제 정보와의 동기화 정확성

---

## Optional | 테스트 예시 (Task 3)

### test_realtime.json 파일
- 평가 데이터 (조교 평가로만 사용)
- `/data/test_realtime.json` 파일에 대해 작동하도록 코드 작성

### test_realtime.json 예시

```json
[
  {
    "user": "새로 업데이트된 셔틀버스 정류장이 있을까요?"
  },
  {
    "user": "5월 이후로 변동된 학사일정이 있을까요?"
  },
  {
    "user": "다음주 학식 뭐 나와요?"
  },
  {
    "user": "가장 최근에 올라온 공지사항은 언제 게시되었나요?"
  }
]
```

---

## Optional | system (Task 3 출력)

### realtime_output.json
- `user`: 질문 (JSON 파일)
- `model`: 질문에 맞는 챗봇의 응답 생성
- 코드 실행 시 `/outputs` 폴더 아래에 다음과 같은 구조의 JSON 파일 생성

### realtime_output.json 예시

```json
[
  {
    "user": "새로 업데이트된 셔틀버스 정류장이 있을까요?",
    "model": "새로 업데이트 된 정류장은 없습니다."
  },
  {
    "user": "5월 이후로 변동된 학사일정이 있을까요?",
    "model": "6월 3일이 임시공휴일로 지정되었습니다."
  },
  {
    "user": "다음주 학식 뭐 나와요?",
    "model": "다음주 월요일 아침은 밥, 미역국, 계란말이, 김치, 불고기가 나오고..."
  },
  {
    "user": "가장 최근에 올라온 공지사항은 언제 게시되었나요?",
    "model": "5월 26일에 '2024년 교육연구 학생지도비 예결산 현황 및 지급..."
  }
]
```

### 파일 구조
```
data/
  test_chat.json
  test_cls.json
  test_realtime.json
  train.json
  valid.json
outputs/
  chat_output.json
  cls_output.json
  realtime_output.json  ← 여기에 생성
```

---

## Requirements

- Python 3.10.12
- torch 2.5.1
- Pytorch-lightning 2.4.0 (사용할 경우)
- 필요 패키지 설치 가능
- **[제출]** `requirements.txt` (본인 local에 설치한 패키지 정보)

패키지 목록 생성 명령어:
```bash
pip freeze > requirements.txt
```

---

## Directory Structure & Filename

```
Termproject_{조}/
├── data/
│   ├── test_cls.json
│   ├── test_chat.json
│   └── (test_realtime.json)
├── src/
│   └── classifier.ipynb
├── model/
│   └── model.bin
├── outputs/
│   ├── cls_output.json
│   ├── chat_output.json
│   └── realtime_output.json
├── chatbot_ui.py
├── chatbot.sh
├── realtime_model.py
└── requirements.txt
└── README.md
```

**주의사항:**
1. 오른쪽 경로 참고하여 유동적으로 구성할 것
2. 빨간색으로 표기된 경로 구조는 평가를 위해 그대로 사용
3. 평가 시 `classifier.ipynb`와 `chatbot.sh` 만 실행!!

### 실행 흐름
```
src/classifier.ipynb 실행  →  cls_output.json 생성
chatbot.sh 실행            →  chat_output.json / realtime_output.json 생성 + UI 실행
```

---

## Term Project Submission

### 텀프로젝트 최종 제출 안내

| 항목 | 내용 |
|------|------|
| 제출 방법 | 사이버캠퍼스 |
| 파일 제출 | 소스코드, 모델 파일 및 다운로드 링크, 발표자료, UI 영상 |
| 파일명 | `Termproject_{이름}.zip` |
| 제출 기한 | **6월 12일(금) 밤 12시** |

### 제출 유의사항
- 전체 코드 압축 후 제출
- Colab 환경에서 실행 가능한 `.ipynb` 또는 `.py` 형식으로 제출
- 용량 클 경우 Google Drive에 올리고 공유 (다운로드 받을 수 있도록 설정)
- 제출 전 코드 정상 작동 확인
- UI 작동 영상 (2분 내외)
- 발표 자료 (5분 내외)
  - 구현 방법 + 챗 인터페이스 동작 여부