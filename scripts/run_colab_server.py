"""Colab용 충봇 서버 실행 스크립트.

Colab 셀에서 실행:
    exec(open('/content/nlp/scripts/run_colab_server.py').read())
"""
import sys
import os
import asyncio

def _log(msg): print(msg, flush=True)

# 프로젝트 루트 설정
_log('[1/5] 경로 설정...')
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PROJECT_ROOT, 'src'))
os.chdir(os.path.join(PROJECT_ROOT, 'src'))

# pyngrok 설치
_log('[2/5] pyngrok 설치...')
import subprocess as _sp
_sp.run([sys.executable, '-m', 'pip', 'install', 'pyngrok', '-q'], check=True)

# Colab 비동기 루프 충돌 방지
_log('[3/5] nest_asyncio 적용...')
import nest_asyncio
nest_asyncio.apply()

import uvicorn

# LLM 워밍업 (서버 기동 전)
_log('[4/5] LLM 모듈 로드 + 워밍업 (1~2분 소요)...')
from chain import warmup_llm
warmup_llm()

# FastAPI 앱 임포트 (Web UI 포함)
_log('[5/5] FastAPI 앱 기동...')
sys.path.insert(0, PROJECT_ROOT)
from chatbot_ui import app

# port=0 → OS가 빈 포트 자동 할당
config = uvicorn.Config(app, host='0.0.0.0', port=0, log_level='warning')
_server = uvicorn.Server(config)

async def _run():
    asyncio.create_task(_server.serve())
    while not _server.started:
        await asyncio.sleep(0.1)

    PORT = _server.servers[0].sockets[0].getsockname()[1]

    from pyngrok import ngrok
    ngrok.set_auth_token(os.environ.get('NGROK_AUTH_TOKEN', '3Eka9kUdklqUzIJCYVB45W1LCKF_4SPmowW4WforyvcpEG697'))
    public_url = ngrok.connect(PORT)
    print(f'접속 URL: {public_url}', flush=True)

    while True:
        await asyncio.sleep(3600)

asyncio.get_event_loop().run_until_complete(_run())
