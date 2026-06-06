"""Colab용 충봇 서버 실행 스크립트.

Colab 셀에서 실행:
    exec(open('/content/nlp/scripts/run_colab_server.py').read())
"""
import sys
import os
import asyncio

def _log(msg): print(msg, flush=True)

# 프로젝트 루트 설정
_log('[1/4] 경로 설정...')
PROJECT_ROOT = '/content/nlp'
sys.path.insert(0, f'{PROJECT_ROOT}/src')
os.chdir(f'{PROJECT_ROOT}/src')

# Colab 비동기 루프 충돌 방지
_log('[2/4] nest_asyncio 적용...')
import nest_asyncio
nest_asyncio.apply()

import uvicorn

# LLM 워밍업 (서버 기동 전)
_log('[3/4] LLM 모듈 로드 + 워밍업 (1~2분 소요)...')
from chain import warmup_llm
warmup_llm()

# FastAPI 앱 임포트 (Web UI 포함)
_log('[4/4] FastAPI 앱 기동...')
sys.path.insert(0, '/content/nlp')
from chatbot_ui import app

# port=0 → OS가 빈 포트 자동 할당 (포트 충돌 없음)
config = uvicorn.Config(app, host='0.0.0.0', port=0, log_level='warning')
_server = uvicorn.Server(config)

async def _start_server():
    asyncio.create_task(_server.serve())
    while not _server.started:
        await asyncio.sleep(0.1)

asyncio.get_event_loop().run_until_complete(_start_server())

# 실제 할당된 포트 확인
PORT = _server.servers[0].sockets[0].getsockname()[1]

print(f'✅ 충봇 서버 실행 중 (포트 {PORT})', flush=True)
print(f'   Colab 사이드바 → 포트 탭에서 URL 확인')
print(f'   API 문서: :{PORT}/docs  |  헬스체크: :{PORT}/health')
print()
print('사용 예시 (같은 런타임 내):')
print(f'  import requests')
print(f'  r = requests.post("http://localhost:{PORT}/chat", json={{"question": "오늘 학식 메뉴 뭐야?"}})')
print(f'  print(r.json()["answer"])')
