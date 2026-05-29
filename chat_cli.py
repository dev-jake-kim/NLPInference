from __future__ import annotations

import json
import sys

import requests

from config import USE_RAG

BASE_URL = "http://127.0.0.1:9000"


def ask(question: str, top_k: int = 5, use_rag: bool = True) -> dict:
    resp = requests.post(
        f"{BASE_URL}/chat",
        json={"question": question, "top_k": top_k, "use_rag": use_rag},
        timeout=300,
    )
    resp.raise_for_status()
    return resp.json()


def print_result(data: dict) -> None:
    tool_calls = data.get("tool_calls", [])
    if tool_calls:
        print("\n[도구 호출]")
        for tc in tool_calls:
            args_str = ", ".join(f"{k}={v}" for k, v in tc["tool_args"].items())
            print(f"  [{tc['iteration']}] {tc['tool_name']}({args_str})")
            preview = tc["result_text"][:200].replace("\n", " ")
            print(f"      → {preview}")

    print(f"\n[답변]\n{data['answer']}")

    sources = data.get("sources", [])
    if sources:
        print("\n[출처]")
        for i, s in enumerate(sources, 1):
            print(f"  {i}. {s['title']}")
            if s["url"]:
                print(f"     {s['url']}")

    prompt_t = data.get("prompt_tokens", 0)
    completion_t = data.get("completion_tokens", 0)
    ctx = data.get("ctx_size", 0)
    if prompt_t or completion_t:
        total = prompt_t + completion_t
        pct = total / ctx * 100 if ctx else 0
        bar_filled = int(pct / 5)
        bar = "█" * bar_filled + "░" * (20 - bar_filled)
        print(
            f"\n[토큰] prompt={prompt_t} / completion={completion_t} / "
            f"합계={total} / ctx={ctx} ({pct:.1f}%) [{bar}]"
        )


def main() -> None:
    use_rag = USE_RAG
    print("충봇 CLI — 종료: Ctrl+C 또는 'exit' | RAG 토글: '/rag'\n")
    print(f"[RAG: {'ON' if use_rag else 'OFF'}]")
    while True:
        try:
            question = input("질문> ").strip()
        except (KeyboardInterrupt, EOFError):
            print()
            break

        if not question:
            continue
        if question.lower() in {"exit", "quit", "종료"}:
            break
        if question.lower() == "/rag":
            use_rag = not use_rag
            print(f"[RAG {'ON' if use_rag else 'OFF'}으로 전환됨]")
            print()
            continue

        try:
            data = ask(question, use_rag=use_rag)
            if not use_rag:
                print(f"[RAG OFF — 도구만 사용]")
            print_result(data)
        except requests.exceptions.ConnectionError:
            print(f"서버에 연결할 수 없습니다 ({BASE_URL}). scripts/run_server.sh 로 서버를 먼저 시작하세요.")
        except requests.exceptions.HTTPError as exc:
            print(f"서버 오류: {exc}")
        except Exception as exc:
            print(f"오류: {exc}")

        print()


if __name__ == "__main__":
    main()
