"""Google Drive에 nlp.zip을 업로드(덮어쓰기)하는 스크립트.

최초 실행 시 브라우저 OAuth 인증이 열립니다.
이후 토큰은 ~/.config/nlp-colab/token.json에 캐시됩니다.

사전 준비:
  1. pip install google-api-python-client google-auth-oauthlib
  2. GCP 콘솔 → OAuth 2.0 클라이언트 ID(데스크톱 앱) → JSON 다운로드
     → scripts/google_credentials.json 으로 저장 (gitignore 등록 필요)

사용:
  python scripts/upload_to_drive.py [--zip <path>] [--file-id <id>]
"""
import argparse
import os
import sys
from pathlib import Path

SCOPES = ["https://www.googleapis.com/auth/drive"]
TOKEN_PATH = Path.home() / ".config" / "nlp-colab" / "token.json"
CREDS_PATH = Path(__file__).parent / "google_credentials.json"

# 기존 nlp.zip 파일 ID (Drive에서 확인된 값)
DEFAULT_FILE_ID = "1GXNbfwQn1uu-2cejjqwpvBTqFqyVzYXF"
DEFAULT_ZIP = Path(__file__).parent.parent / "nlp.zip"


def _get_credentials():
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request

    creds = None
    TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)

    if TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not CREDS_PATH.exists():
                print(f"[오류] {CREDS_PATH} 파일이 없습니다.")
                print("  GCP 콘솔 → API 및 서비스 → 사용자 인증 정보")
                print("  → OAuth 2.0 클라이언트 ID(데스크톱 앱) 생성 → JSON 다운로드")
                print(f"  → {CREDS_PATH} 로 저장")
                sys.exit(1)
            flow = InstalledAppFlow.from_client_secrets_file(str(CREDS_PATH), SCOPES)
            flow.redirect_uri = "urn:ietf:wg:oauth:2.0:oob"
            auth_url, _ = flow.authorization_url(prompt="consent")
            print("\n아래 URL을 브라우저에서 열고 허용 후 나오는 코드를 붙여넣으세요:")
            print(f"\n  {auth_url}\n")
            code = input("인증 코드: ").strip()
            flow.fetch_token(code=code)
            creds = flow.credentials

        TOKEN_PATH.write_text(creds.to_json())

    return creds


def upload(zip_path: Path, file_id: str) -> None:
    try:
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
    except ImportError:
        print("[오류] 의존성 없음. 아래 명령으로 설치하세요:")
        print("  pip install google-api-python-client google-auth-oauthlib")
        sys.exit(1)

    if not zip_path.exists():
        print(f"[오류] {zip_path} 없음 — 먼저 pack_for_colab.sh 실행")
        sys.exit(1)

    size_mb = zip_path.stat().st_size / 1024 / 1024
    print(f"[업로드] {zip_path.name} ({size_mb:.0f} MB) → Drive 파일 ID: {file_id}")

    creds = _get_credentials()
    service = build("drive", "v3", credentials=creds)

    media = MediaFileUpload(
        str(zip_path),
        mimetype="application/zip",
        resumable=True,
        chunksize=10 * 1024 * 1024,  # 10MB 청크
    )

    request = service.files().update(fileId=file_id, media_body=media)

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            pct = int(status.progress() * 100)
            print(f"\r  진행: {pct}%", end="", flush=True)

    print(f"\n[완료] https://drive.google.com/file/d/{file_id}/view")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--zip", type=Path, default=DEFAULT_ZIP)
    parser.add_argument("--file-id", default=DEFAULT_FILE_ID)
    args = parser.parse_args()
    upload(args.zip, args.file_id)


if __name__ == "__main__":
    main()
