---
name: colab-deploy
description: NLPInference 프로젝트를 zip으로 패킹 → Google Drive 업로드 → Colab 실행 안내까지 한 번에 처리
argument-hint: "[--skip-pack] [--skip-upload] [--file-id <drive_file_id>]"
level: 2
---

<Purpose>
로컬 변경사항을 Colab에 빠르게 반영한다.
  1. pack  — scripts/pack_for_colab.sh 실행 → nlp.zip 생성
  2. upload — scripts/upload_to_drive.py 실행 → Drive의 nlp.zip 덮어쓰기
  3. guide  — Colab에서 zip 재추출 + 서버 실행 명령 출력
</Purpose>

<Use_When>
- 로컬 코드 변경 후 Colab에서 재실행하고 싶을 때
- nlp.zip을 최신화해 Drive에 올리고 싶을 때
</Use_When>

<Do_Not_Use_When>
- 처음 Drive 연동을 설정하지 않은 경우 → 아래 Setup 섹션 먼저 수행
- zip이 이미 최신이고 업로드만 다시 하고 싶을 때 → --skip-pack 사용
</Do_Not_Use_When>

<Setup>
최초 1회만 필요:

1. 의존성 설치:
   pip install google-api-python-client google-auth-oauthlib

2. GCP OAuth 자격증명 생성:
   - https://console.cloud.google.com → API 및 서비스 → 사용자 인증 정보
   - OAuth 2.0 클라이언트 ID → 애플리케이션 유형: 데스크톱 앱 → 생성
   - JSON 다운로드 → scripts/google_credentials.json 으로 저장

3. 토큰 초기화 (첫 업로드 시 브라우저 열림):
   python scripts/upload_to_drive.py
   → ~/.config/nlp-colab/token.json 생성됨 (이후 자동 사용)

주의: scripts/google_credentials.json 은 절대 git에 커밋하지 말 것 (.gitignore 등록 필요)
</Setup>

<DriveFileId>
현재 Drive에 등록된 nlp.zip 파일 ID: 1GXNbfwQn1uu-2cejjqwpvBTqFqyVzYXF
변경된 경우 scripts/upload_to_drive.py의 DEFAULT_FILE_ID 수정 또는 --file-id 인자 사용
</DriveFileId>

<Workflow>
args 파싱:
  --skip-pack   : pack 단계 생략 (기존 nlp.zip 그대로 사용)
  --skip-upload : upload 단계 생략 (pack만 실행)
  --file-id     : Drive 파일 ID 지정 (기본값: DEFAULT_FILE_ID)

STEP 1 — PACK (skip-pack 없으면 실행)
  bash scripts/pack_for_colab.sh
  완료 후 nlp.zip 크기 확인 출력

STEP 2 — UPLOAD (skip-upload 없으면 실행)
  python scripts/upload_to_drive.py [--file-id <id>]
  진행률 출력 → 완료 시 Drive 링크 출력

STEP 3 — GUIDE
  아래 Colab 실행 가이드를 출력:

  ── Colab 실행 방법 ──────────────────────────────────
  # 1) Drive 마운트 + 최신 zip 추출
  from google.colab import drive
  drive.mount('/content/drive')
  !rm -rf /content/nlp
  !unzip -q /content/drive/MyDrive/nlp.zip -d /content/nlp

  # 2) Task별 실행
  # [Task 1] 분류기
  %cd /content/nlp/src
  !conda run -n LangC python run_classifier.py   # 또는 venv 경우: !python run_classifier.py

  # [Task 2] 서버 (nest_asyncio 방식)
  exec(open('/content/nlp/scripts/run_colab_server.py').read())

  # [Task 3] 실시간 추론
  %cd /content/nlp/src
  !python realtime_model.py
  ──────────────────────────────────────────────────────
</Workflow>

<KnownIssues>
- 첫 업로드 시 브라우저가 열려 Google 계정 승인 필요 (headless 환경에서는 --noauth_local_webserver 방식으로 대체)
- 1.27GB zip 업로드 시간: 약 2~5분 (네트워크 환경에 따라 상이)
- Colab에서 zip 추출 시간: 약 1~2분
- run_colab_server.py의 nest_asyncio + uvicorn loop_factory 충돌 → asyncio.create_task 방식으로 수정됨 (현재 버전 정상)
</KnownIssues>
