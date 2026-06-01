"""chatbot_ui.py — 충봇 UI 및 배치 추론 진입점.

실행 모드:
  --batch  : data/test_chat.json 읽어 outputs/chat_output.json 생성
  --ui     : Gradio 웹 UI 실행 (기본 포트 7860)
  (기본값)  : --ui
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DATA_DIR = Path("data")
OUTPUTS_DIR = Path("outputs")
OUTPUTS_DIR.mkdir(exist_ok=True)


def run_batch() -> None:
    """test_chat.json → chat_output.json"""
    from chain import run_chain

    input_path = DATA_DIR / "test_chat.json"
    output_path = OUTPUTS_DIR / "chat_output.json"

    with open(input_path, encoding="utf-8") as f:
        items = json.load(f)

    results = []
    for item in items:
        question = item.get("user", "")
        print(f"  Q: {question[:60]}")
        try:
            r = run_chain(question, use_rag=False)
            answer = r["answer"]
        except Exception as exc:
            answer = f"[오류] {exc}"
        print(f"  A: {answer[:80]}")
        results.append({"user": question, "model": answer})

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\n저장 완료: {output_path}")


def run_ui() -> None:
    """Gradio 기반 챗봇 UI 실행"""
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
        ],
        theme=gr.themes.Soft(),
    )
    demo.launch(server_name="0.0.0.0", server_port=7860, share=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", action="store_true", help="배치 추론 모드")
    parser.add_argument("--ui", action="store_true", help="UI 실행 모드")
    args = parser.parse_args()

    if args.batch:
        run_batch()
    else:
        run_ui()
