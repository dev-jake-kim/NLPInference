from __future__ import annotations

import logging
import logging.handlers
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # .env → os.environ; 이미 설정된 값은 덮어쓰지 않음

os.environ.setdefault("CUDA_VISIBLE_DEVICES", "0")

BASE_DIR = Path(__file__).resolve().parent.parent  # src/ 의 부모 = 프로젝트 루트
RAGDATA_PATH = BASE_DIR / "Ragdata" / "enriched.jsonl"
ROOT_DATA_PATH = BASE_DIR / "enriched.jsonl"

DATA_PATH = Path(
    os.getenv(
        "NLP_DATA_PATH",
        str(RAGDATA_PATH if RAGDATA_PATH.exists() else ROOT_DATA_PATH),
    )
)
CHROMA_PATH = Path(os.getenv("CHROMA_PATH", str(BASE_DIR / "chroma_db")))

DOC_COLLECTION = os.getenv("DOC_COLLECTION", "doc_store")
QUESTION_COLLECTION = os.getenv("QUESTION_COLLECTION", "question_store")

EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME", "BAAI/bge-m3")
EMBEDDING_BATCH_SIZE = int(os.getenv("EMBEDDING_BATCH_SIZE", "128"))

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen3:14b")
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.0"))
LLM_NUM_CTX = int(os.getenv("LLM_NUM_CTX", "8192"))
LLM_TIMEOUT_SECONDS = int(os.getenv("LLM_TIMEOUT_SECONDS", "180"))

DEFAULT_TOP_K = int(os.getenv("DEFAULT_TOP_K", "5"))
SERVER_HOST = os.getenv("SERVER_HOST", "0.0.0.0")
SERVER_PORT = int(os.getenv("SERVER_PORT", "9000"))

NAVER_CLIENT_ID = os.getenv("NAVER_CLIENT_ID", "")
NAVER_CLIENT_SECRET = os.getenv("NAVER_CLIENT_SECRET", "")
KAKAO_REST_API_KEY = os.getenv("KAKAO_REST_API_KEY", "")

AGENT_MAX_ROUNDS = int(os.getenv("AGENT_MAX_ROUNDS", os.getenv("AGENT_MAX_ITERATIONS", "4")))
AGENT_MAX_ITERATIONS = AGENT_MAX_ROUNDS  # deprecated alias
AGENT_VERBOSE = os.getenv("AGENT_VERBOSE", "false").lower() == "true"
ROUND_SUMMARY_MAX_CHARS = int(os.getenv("ROUND_SUMMARY_MAX_CHARS", "400"))
ROUND_SUMMARIZE = os.getenv("ROUND_SUMMARIZE", "true").lower() == "true"
JUDGE_ENABLED = os.getenv("JUDGE_ENABLED", "true").lower() == "true"
USE_RAG = os.getenv("USE_RAG", "true").lower() == "true"

LOG_FILE = os.getenv("LOG_FILE", str(BASE_DIR / "logs" / "chatbot.log"))
CONTEXT_LOG_FILE = os.getenv("CONTEXT_LOG_FILE", str(BASE_DIR / "logs" / "context.log"))
TOOLS_LOG_FILE = os.getenv("TOOLS_LOG_FILE", str(BASE_DIR / "logs" / "tools.log"))
LOG_LEVEL = os.getenv("LOG_LEVEL", "WARNING").upper()

_log_level = getattr(logging, LOG_LEVEL, logging.WARNING)
_log_fmt = logging.Formatter(
    "%(asctime)s [%(name)s] %(levelname)s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

_root = logging.getLogger()
_root.setLevel(_log_level)

if LOG_FILE:
    _log_path = Path(LOG_FILE)
    _log_path.parent.mkdir(parents=True, exist_ok=True)
    _fh = logging.handlers.RotatingFileHandler(
        _log_path, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    _fh.setFormatter(_log_fmt)
    _root.addHandler(_fh)
else:
    _sh = logging.StreamHandler()
    _sh.setFormatter(_log_fmt)
    _root.addHandler(_sh)

# HTTP 클라이언트 라이브러리 로그 억제
for _noisy in ("urllib3", "httpx", "httpcore", "requests", "hpack", "h11"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)
