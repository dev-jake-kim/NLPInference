"""Colab용 충봇 서버 실행 스크립트.

Colab 셀에서 실행:
    exec(open('/content/nlp/scripts/run_colab_server.py').read())
"""
import sys
import os
import asyncio

# 프로젝트 루트 설정
PROJECT_ROOT = '/content/nlp'
sys.path.insert(0, f'{PROJECT_ROOT}/src')
os.chdir(f'{PROJECT_ROOT}/src')

# Colab 비동기 루프 충돌 방지
import nest_asyncio
nest_asyncio.apply()

import uvicorn
from google.colab.output import eval_js

PORT = int(os.getenv('SERVER_PORT', '9000'))

# 이미 사용 중인 포트 해제 (재실행 시 충돌 방지)
import subprocess
subprocess.run(['fuser', '-k', f'{PORT}/tcp'], capture_output=True)
import time; time.sleep(1)

# LLM 워밍업 (서버 기동 전)
from chain import warmup_llm
warmup_llm()

# FastAPI 앱 임포트
from server import app

# nest_asyncio + 최신 uvicorn 호환: threading 대신 create_task 사용
# uvicorn.run()은 loop_factory 인자로 nest_asyncio 패치와 충돌함
config = uvicorn.Config(app, host='0.0.0.0', port=PORT, log_level='warning')
_server = uvicorn.Server(config)

async def _start_server():
    asyncio.create_task(_server.serve())
    while not _server.started:
        await asyncio.sleep(0.1)

asyncio.get_event_loop().run_until_complete(_start_server())

# 접속 URL 출력
proxy_url = eval_js(f'google.colab.kernel.proxyPort({PORT})')
print(f'✅ 충봇 서버 실행 중')
print(f'   Colab 프록시: {proxy_url}')
print(f'   API 문서:     {proxy_url}/docs')
print(f'   헬스체크:     {proxy_url}/health')
print(f'   채팅 엔드포인트: POST {proxy_url}/chat')
print()
print('사용 예시:')
print(f'  import requests')
print(f'  r = requests.post("{proxy_url}/chat", json={{"question": "오늘 학식 메뉴 뭐야?"}}, verify=False)')
print(f'  print(r.json()["answer"])')
