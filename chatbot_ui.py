"""chatbot_ui.py — 충봇 Web UI (FastAPI + SSE)"""
from __future__ import annotations

import asyncio
import json
import queue
import sys
import threading
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, StreamingResponse

sys.path.insert(0, str(Path(__file__).parent / "src"))

# 서버 시작 시 로그 초기화
_LOG_DIR = Path(__file__).parent / "logs"
_LOG_DIR.mkdir(parents=True, exist_ok=True)
for _f in (_LOG_DIR / "chatbot.log", _LOG_DIR / "context.log", _LOG_DIR / "tools.log"):
    _f.write_text("", encoding="utf-8")

_STATIC = Path(__file__).parent / "static"
app = FastAPI(title="충봇")


@app.get("/", response_class=HTMLResponse)
async def index():
    return (_STATIC / "index.html").read_text(encoding="utf-8")


@app.post("/chat/stream")
async def chat_stream(request: Request):
    body = await request.json()
    question: str = body.get("question", "").strip()
    history: list = body.get("history", [])

    async def generate():
        if not question:
            yield _sse({"type": "done"})
            return

        status_q: queue.Queue = queue.Queue()
        result_holder: dict = {}

        def worker():
            from chain import run_chain
            def on_status(msg: str):
                status_q.put({"type": "status", "content": msg})
            try:
                r = run_chain(question, use_rag=False, status_cb=on_status, history=history)
                result_holder["data"] = r
            except Exception as exc:
                result_holder["data"] = {"answer": f"[오류] {exc}", "tool_calls": [], "sources": []}
            finally:
                status_q.put(None)

        threading.Thread(target=worker, daemon=True).start()

        while True:
            try:
                event = status_q.get_nowait()
            except queue.Empty:
                await asyncio.sleep(0.05)
                continue
            if event is None:
                break
            yield _sse(event)

        r = result_holder.get("data", {"answer": "오류", "tool_calls": []})

        raw_calls = r.get("tool_calls", [])
        if raw_calls:
            calls = [
                {
                    "tool_name": tc["tool_name"],
                    "tool_args": tc.get("tool_args", {}),
                    "result_text": tc.get("result_text", "")[:200],
                    "iteration": tc.get("iteration", 0),
                }
                for tc in raw_calls
            ]
            yield _sse({"type": "tools", "calls": calls})

        for char in r.get("answer", ""):
            yield _sse({"type": "token", "content": char})
            await asyncio.sleep(0.008)

        yield _sse({"type": "done"})

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _sse(data: dict) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


if __name__ == "__main__":
    print("충봇 서버 시작 → http://0.0.0.0:7860", flush=True)
    uvicorn.run(app, host="0.0.0.0", port=7860, log_level="warning")
