"""멀티 모델 벤치마크 — 동일 쿼리 10개를 여러 모델로 실행해 비교한다."""
from __future__ import annotations

import json
import time
from datetime import date

from chain import run_chain

MODELS = [
    "qwen3:14b",              # baseline (Q4_K_M ~9.3GB)
    "solar-pro",              # Upstage 한국어 특화 22B ~13GB
    "exaone3.5:7.8b-q8_0",   # LG 한국어 특화 7.8B Q8_0 ~8.3GB
    "exaone4.5:33b-q3ks",     # LG 한국어 특화 33B Q3_K_S ~14GB
]

QUERIES: list[tuple[str, str, str]] = [
    # (id, type, query)
    ("TC01", "single",  "정문에서 중앙도서관까지 걸어서 얼마나 걸려?"),
    ("TC02", "single",  "오늘 점심 식단 알려줘"),
    ("TC03", "single",  "충남대 최근 뉴스 검색해줘"),
    ("TC04", "chain2",  "컴퓨터인공지능학부 최신 공지 3개 제목 알려줘"),
    ("TC05", "chain2",  "정문 근처 카페 추천해줘. 거기서 중앙도서관까지 얼마나 걸려?"),
    ("TC06", "chain2",  "오늘 저녁 식단이랑 정문 근처 맛집도 같이 알려줘"),
    ("TC07", "chain2",  "경영학부 홈페이지에서 교학팀 연락처 찾아줘"),
    ("TC08", "chain2",  "공대에서 농대까지 얼마나 걸려? 그리고 농대 근처 식당도 추천해줘"),
    ("TC09", "chain3",  "소프트웨어중심사업단 최신 공지사항 내용 알려줘"),
    ("TC10", "chain3",  "충남대 취업 관련 최신 뉴스 검색하고 취업지원센터 홈페이지 주소도 찾아줘"),
]

# 각 TC별 기대 도구 (정확성 평가용)
EXPECTED_TOOLS: dict[str, list[str]] = {
    "TC01": ["route_time_tool"],
    "TC02": ["cnu_menu_tool"],
    "TC03": ["web_search_tool"],
    "TC04": ["lookup_cnu_url", "fetch_cnu_page"],
    "TC05": ["nearby_places_tool", "route_time_tool"],
    "TC06": ["cnu_menu_tool", "nearby_places_tool"],
    "TC07": ["lookup_cnu_url", "fetch_cnu_page"],
    "TC08": ["route_time_tool", "nearby_places_tool"],
    "TC09": ["lookup_cnu_url", "fetch_cnu_page"],
    "TC10": ["web_search_tool", "lookup_cnu_url"],
}


def _check_tools(tc_id: str, actual_tools: list[str]) -> tuple[bool, str]:
    """기대 도구가 모두 호출됐는지 확인. (중복 제거 후 비교)"""
    expected = EXPECTED_TOOLS.get(tc_id, [])
    actual_set = set(actual_tools)
    missing = [t for t in expected if t not in actual_set]
    if missing:
        return False, f"미호출: {missing}"
    return True, "OK"


def _count_duplicates(tool_calls: list[dict]) -> int:
    """(tool_name, repr(args)) 기준 중복 호출 횟수."""
    seen: set[tuple] = set()
    dups = 0
    for tc in tool_calls:
        key = (tc.get("tool_name", ""), repr(sorted(tc.get("tool_args", {}).items())))
        if key in seen:
            dups += 1
        seen.add(key)
    return dups


def run_model_benchmark(model: str) -> list[dict]:
    print(f"\n{'='*70}")
    print(f"  모델: {model}")
    print(f"{'='*70}")
    results = []
    for tc_id, tc_type, query in QUERIES:
        print(f"\n[{tc_id}] {query[:60]}")
        t0 = time.time()
        try:
            r = run_chain(query, use_rag=False, model=model)
            elapsed = round(time.time() - t0, 1)
            tool_names = [t["tool_name"] for t in r.get("tool_calls", [])]
            ok, note = _check_tools(tc_id, tool_names)
            dups = _count_duplicates(r.get("tool_calls", []))
            verdict = "✅" if ok and dups == 0 else ("⚠️" if ok else "❌")
            print(f"  {verdict} {elapsed}s | 도구: {tool_names} | {note}")
            if dups:
                print(f"  ⚠️ 중복 호출 {dups}회")
            results.append({
                "id": tc_id,
                "type": tc_type,
                "query": query,
                "tools": tool_names,
                "tool_count": len(tool_names),
                "duplicates": dups,
                "tool_ok": ok,
                "tool_note": note,
                "verdict": verdict,
                "elapsed": elapsed,
                "answer_preview": r.get("answer", "")[:300],
                "error": None,
            })
        except Exception as e:
            elapsed = round(time.time() - t0, 1)
            print(f"  ❌ ERROR {elapsed}s: {e}")
            results.append({
                "id": tc_id, "type": tc_type, "query": query,
                "tools": [], "tool_count": 0, "duplicates": 0,
                "tool_ok": False, "tool_note": str(e), "verdict": "❌",
                "elapsed": elapsed, "answer_preview": "", "error": str(e),
            })
    return results


def _score(results: list[dict]) -> dict:
    total = len(results)
    passed = sum(1 for r in results if r["verdict"] == "✅")
    warn   = sum(1 for r in results if r["verdict"] == "⚠️")
    failed = sum(1 for r in results if r["verdict"] == "❌")
    avg_time = round(sum(r["elapsed"] for r in results) / total, 1)
    total_dups = sum(r["duplicates"] for r in results)
    return {"passed": passed, "warn": warn, "failed": failed,
            "avg_time": avg_time, "total_dups": total_dups}


def generate_md(all_results: dict[str, list[dict]], out_path: str) -> None:
    lines = [
        f"# 멀티 모델 벤치마크 — {date.today()}",
        "",
        "## 모델 요약",
        "",
        "| 모델 | ✅ 통과 | ⚠️ 경고 | ❌ 실패 | 평균 응답 | 중복 호출 |",
        "|------|--------|--------|--------|----------|----------|",
    ]
    for model, results in all_results.items():
        s = _score(results)
        lines.append(
            f"| `{model}` | {s['passed']} | {s['warn']} | {s['failed']} "
            f"| {s['avg_time']}s | {s['total_dups']} |"
        )

    lines += ["", "---", "", "## 테스트별 상세 결과", ""]
    for tc_id, _, query in QUERIES:
        lines.append(f"### {tc_id} — {query}")
        lines.append("")
        lines.append("| 모델 | 판정 | 호출 도구 | 중복 | 시간 |")
        lines.append("|------|------|-----------|------|------|")
        for model, results in all_results.items():
            r = next((x for x in results if x["id"] == tc_id), None)
            if r is None:
                continue
            tools_str = ", ".join(r["tools"]) or "(없음)"
            lines.append(
                f"| `{model}` | {r['verdict']} | {tools_str} | {r['duplicates']} | {r['elapsed']}s |"
            )
        lines.append("")
        for model, results in all_results.items():
            r = next((x for x in results if x["id"] == tc_id), None)
            if r and r["answer_preview"]:
                lines.append(f"**{model} 답변**: {r['answer_preview'][:200]}")
                lines.append("")
        lines.append("---")
        lines.append("")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"\n[MD 저장] {out_path}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=MODELS,
                        help="테스트할 모델 태그 목록")
    parser.add_argument("--out", default=f"docs/benchmark-{date.today()}.md")
    args = parser.parse_args()

    all_results: dict[str, list[dict]] = {}
    for model in args.models:
        all_results[model] = run_model_benchmark(model)

    # JSON 저장
    json_path = args.out.replace(".md", ".json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2)
    print(f"[JSON 저장] {json_path}")

    # MD 리포트
    generate_md(all_results, args.out)

    # 최종 요약 출력
    print("\n" + "="*70)
    print("  최종 요약")
    print("="*70)
    for model, results in all_results.items():
        s = _score(results)
        print(f"  {model:30} 통과:{s['passed']}/경고:{s['warn']}/실패:{s['failed']}  "
              f"평균 {s['avg_time']}s  중복 {s['total_dups']}회")
