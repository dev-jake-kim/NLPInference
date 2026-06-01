"""chatbot_ui.py — 충봇 Gradio UI 진입점."""
from __future__ import annotations

import sys
from pathlib import Path

# src/ 를 import 경로에 추가
sys.path.insert(0, str(Path(__file__).parent / "src"))

import gradio as gr
from chain import run_chain


def respond(message: str, history: list) -> str:
    try:
        r = run_chain(message, use_rag=False)
        return r["answer"]
    except Exception as exc:
        return f"[오류] {exc}"


demo = gr.ChatInterface(
    fn=respond,
    title="충봇 — 충남대학교 AI 챗봇",
    description="충남대학교 관련 질문을 입력하세요.",
    examples=[
        "졸업까지 몇 학점을 들어야 하나요?",
        "오늘 점심 메뉴 알려줘",
        "다음주에 셔틀버스는 정상 운행하나요?",
        "이번 학기 수강신청은 언제 시작하나요?",
        "정문에서 중앙도서관까지 걸어서 얼마나 걸려?",
    ],
    theme=gr.themes.Soft(),
)

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=7860, share=False)
