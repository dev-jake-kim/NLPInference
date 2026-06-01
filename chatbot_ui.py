"""chatbot_ui.py — 충봇 Web UI

경로:
  /         → 디버그 모드 (도구 호출 상세, 컨텍스트 윈도우)
  /chatbot  → 사용자 모드 (스트리밍, ChatGPT 스타일)
"""
from __future__ import annotations

import queue
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import gradio as gr
from fastapi import FastAPI
import uvicorn

# ── 공통 CSS ──────────────────────────────────────────────────────────────────
CSS = """
/* 전체 컨테이너 */
.gradio-container { max-width: 860px !important; margin: 0 auto !important; font-family: 'Segoe UI', sans-serif; }

/* 헤더 */
.app-header { text-align: center; padding: 24px 0 8px; }
.app-header h1 { font-size: 1.8rem; font-weight: 700; color: #1a1a1a; margin: 0; }
.app-header p  { color: #666; margin: 4px 0 0; font-size: 0.95rem; }

/* 채팅창 */
.chatbot-wrap .wrap { border: none !important; box-shadow: none !important; }
div[data-testid="chatbot"] { border-radius: 12px; border: 1px solid #e5e7eb !important; }

/* 메시지 버블 */
.message.user   { background: #2563eb !important; color: #fff !important; border-radius: 18px 18px 4px 18px !important; }
.message.bot    { background: #f3f4f6 !important; color: #1a1a1a !important; border-radius: 18px 18px 18px 4px !important; }

/* 상태 메시지 (이탤릭 회색) */
.status-msg { color: #9ca3af !important; font-style: italic; }

/* 입력창 */
.input-row { margin-top: 8px; }
.input-row textarea { border-radius: 24px !important; padding: 12px 18px !important; font-size: 1rem !important; border: 1px solid #d1d5db !important; resize: none; }
.input-row textarea:focus { border-color: #2563eb !important; box-shadow: 0 0 0 2px rgba(37,99,235,.15) !important; }

/* 전송 버튼 */
.send-btn { border-radius: 24px !important; background: #2563eb !important; color: #fff !important; font-weight: 600; min-width: 80px; }
.send-btn:hover { background: #1d4ed8 !important; }

/* 새 대화 버튼 */
.clear-btn { border-radius: 24px !important; color: #6b7280 !important; }

/* 컨텍스트 바 */
.ctx-panel { background: #f9fafb; border-radius: 8px; padding: 10px 14px; margin-top: 8px; font-size: 0.85rem; color: #374151; }

/* 디버그 도구 테이블 */
.debug-table { font-size: 0.82rem; }
"""

TOOL_ICONS = {
    "route_time_tool": "🗺️",
    "nearby_places_tool": "📍",
    "web_search_tool": "🌐",
    "cnu_menu_tool": "🍽️",
    "lookup_cnu_url": "🔗",
    "fetch_cnu_page": "📄",
    "search_knowledge_base": "📚",
}


def _tool_icon(name: str) -> str:
    return TOOL_ICONS.get(name, "🔧")


# ── 공통 실행 함수 ─────────────────────────────────────────────────────────────

def _run_chain_threaded(question: str, status_q: queue.Queue) -> dict:
    """run_chain을 별도 스레드에서 실행, status 업데이트를 queue로 전달."""
    result_holder: dict = {}

    def worker():
        from chain import run_chain
        def on_status(msg: str):
            status_q.put(msg)
        try:
            result_holder["data"] = run_chain(question, use_rag=False, status_cb=on_status)
        except Exception as exc:
            result_holder["data"] = {"answer": f"[오류] {exc}", "tool_calls": [], "sources": []}
        finally:
            status_q.put(None)  # sentinel

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    return result_holder, t


# ── 사용자 모드 (/chatbot) ────────────────────────────────────────────────────

def _build_user_app() -> gr.Blocks:
    with gr.Blocks(css=CSS, title="충봇", theme=gr.themes.Default(
        primary_hue="blue", neutral_hue="gray"
    )) as demo:
        gr.HTML("""
        <div class="app-header">
          <h1>🤖 충봇</h1>
          <p>충남대학교 AI 챗봇</p>
        </div>
        """)

        chatbot = gr.Chatbot(
            type="messages",
            height=520,
            elem_classes=["chatbot-wrap"],
            avatar_images=(None, "https://api.dicebear.com/7.x/bottts/svg?seed=cnu"),
            show_label=False,
            bubble_full_width=False,
        )

        with gr.Row(elem_classes=["input-row"]):
            msg = gr.Textbox(
                placeholder="무엇이든 물어보세요...",
                show_label=False,
                lines=1,
                max_lines=4,
                scale=8,
            )
            send = gr.Button("전송", variant="primary", elem_classes=["send-btn"], scale=1)

        with gr.Row():
            clear = gr.Button("🗑️ 새 대화", elem_classes=["clear-btn"], size="sm")

        def stream_respond(message: str, history: list):
            if not message.strip():
                yield message, history
                return

            history = history + [
                {"role": "user", "content": message},
                {"role": "assistant", "content": "⏳ 답변을 생각하는 중..."},
            ]
            yield "", history  # 입력 초기화 + 초기 상태 표시

            status_q: queue.Queue = queue.Queue()
            result_holder, t = _run_chain_threaded(message, status_q)

            # 도구 사용 상태를 실시간으로 반영
            while True:
                try:
                    status = status_q.get(timeout=1.0)
                    if status is None:
                        break
                    icon = ""
                    for tool, ic in TOOL_ICONS.items():
                        if tool in status:
                            icon = ic
                            break
                    history[-1]["content"] = f"{icon} {status}" if icon else status
                    yield gr.update(), history
                except queue.Empty:
                    pass

            t.join()
            result = result_holder.get("data", {"answer": "오류가 발생했습니다.", "tool_calls": []})
            answer = result.get("answer") or "답변을 생성하지 못했습니다."

            # 토큰 단위 스트리밍
            current = ""
            for char in answer:
                current += char
                history[-1]["content"] = current
                yield gr.update(), history
                time.sleep(0.012)

        msg.submit(stream_respond, [msg, chatbot], [msg, chatbot])
        send.click(stream_respond, [msg, chatbot], [msg, chatbot])
        clear.click(lambda: [], None, chatbot)

    return demo


# ── 디버그 모드 (/) ────────────────────────────────────────────────────────────

def _ctx_bar_html(ctx_size: int = 32768, used: int = 0) -> str:
    if not ctx_size:
        return ""
    pct = min(used / ctx_size * 100, 100)
    filled = int(pct / 5)
    bar = "█" * filled + "░" * (20 - filled)
    color = "#ef4444" if pct > 80 else "#f59e0b" if pct > 60 else "#22c55e"
    return f"""
    <div class="ctx-panel">
      <b>컨텍스트 윈도우</b> &nbsp;
      <span style="font-family:monospace;color:{color}">[{bar}]</span>
      &nbsp; {used:,} / {ctx_size:,} 토큰 ({pct:.1f}%)
    </div>"""


def _build_debug_app() -> gr.Blocks:
    with gr.Blocks(css=CSS, title="충봇 [Debug]", theme=gr.themes.Default(
        primary_hue="violet", neutral_hue="gray"
    )) as demo:
        gr.HTML("""
        <div class="app-header">
          <h1>🛠️ 충봇 <span style="font-size:1rem;color:#7c3aed;font-weight:500">[Debug Mode]</span></h1>
          <p>도구 호출 상세 · 컨텍스트 윈도우 · 전체 라운드 출력</p>
        </div>
        """)

        chatbot = gr.Chatbot(
            type="messages",
            height=380,
            elem_classes=["chatbot-wrap"],
            show_label=False,
            bubble_full_width=False,
        )

        ctx_html = gr.HTML("")

        with gr.Accordion("🔧 도구 호출 상세", open=False) as tool_acc:
            tool_md = gr.Markdown("*(아직 호출 없음)*")

        with gr.Row(elem_classes=["input-row"]):
            msg = gr.Textbox(
                placeholder="질문을 입력하세요...",
                show_label=False, lines=1, scale=8,
            )
            send = gr.Button("전송", variant="primary", elem_classes=["send-btn"], scale=1)

        with gr.Row():
            use_rag = gr.Checkbox(label="RAG 사용", value=False)
            clear = gr.Button("🗑️ 새 대화", elem_classes=["clear-btn"], size="sm")

        def debug_respond(message: str, history: list, rag: bool):
            if not message.strip():
                yield message, history, "", "*(아직 호출 없음)*"
                return

            history = history + [
                {"role": "user", "content": message},
                {"role": "assistant", "content": "⏳ 처리 중..."},
            ]
            yield "", history, "", "*(처리 중...)*"

            # 실행
            from chain import run_chain
            from config import LLM_NUM_CTX
            try:
                result = run_chain(message, use_rag=rag)
            except Exception as exc:
                result = {"answer": f"[오류] {exc}", "tool_calls": [], "sources": []}

            answer = result.get("answer") or "응답 없음"
            tool_calls = result.get("tool_calls", [])
            sources = result.get("sources", [])

            # 답변
            history[-1]["content"] = answer
            if sources:
                src_lines = "\n".join(f"- [{s['title']}]({s['url']})" for s in sources if s.get("url"))
                history[-1]["content"] += f"\n\n**출처:**\n{src_lines}"

            # 컨텍스트 바 (토큰 미집계 시 추정)
            ctx_size = LLM_NUM_CTX
            # 간단히 answer 길이로 추정
            approx_tokens = len(answer) // 2
            ctx = _ctx_bar_html(ctx_size, approx_tokens)

            # 도구 호출 마크다운
            if tool_calls:
                lines = ["| # | 도구 | 인자 | 결과 미리보기 |",
                         "|---|------|------|------------|"]
                for tc in tool_calls:
                    icon = _tool_icon(tc["tool_name"])
                    args = ", ".join(f"`{k}`={repr(v)[:30]}" for k, v in tc.get("tool_args", {}).items())
                    preview = tc.get("result_text", "")[:120].replace("\n", " ").replace("|", "│")
                    blocked = " ⛔" if "[중복 차단]" in tc.get("result_text", "") else ""
                    lines.append(f"| {tc['iteration']} | {icon} **{tc['tool_name']}**{blocked} | {args} | {preview} |")
                tool_text = "\n".join(lines)
            else:
                tool_text = "*(도구 호출 없음)*"

            yield gr.update(), history, ctx, tool_text

        msg.submit(debug_respond, [msg, chatbot, use_rag], [msg, chatbot, ctx_html, tool_md])
        send.click(debug_respond, [msg, chatbot, use_rag], [msg, chatbot, ctx_html, tool_md])
        clear.click(lambda: ([], "", "*(아직 호출 없음)*"), None, [chatbot, ctx_html, tool_md])

    return demo


# ── FastAPI 마운트 ────────────────────────────────────────────────────────────

app = FastAPI(title="충봇")
app = gr.mount_gradio_app(app, _build_debug_app(), path="/")
app = gr.mount_gradio_app(app, _build_user_app(), path="/chatbot")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=7860, log_level="warning")
