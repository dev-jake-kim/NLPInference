"""라운드 결과 → docs/eval/round-{N}.md + .json + score-trend.md 생성."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

EVAL_DIR = Path("docs/eval")

_TYPE_KO = {"single": "단일", "chain": "체인", "composite": "복합"}


# ── 점수 집계 헬퍼 ─────────────────────────────────────────────────────────

def _avg_judge(results: list[dict], dim: str) -> float:
    valid = [r["judge"][dim] for r in results if not r["judge"]["is_error"]]
    return round(sum(valid) / len(valid), 2) if valid else 0.0


def _summary(results: list[dict]) -> dict[str, Any]:
    passed = sum(1 for r in results if r["verdict"] == "✅")
    warned = sum(1 for r in results if r["verdict"] == "⚠️")
    failed = sum(1 for r in results if r["verdict"] == "❌")
    tool_pass = sum(1 for r in results if r["tool_ok"])
    return {
        "passed": passed, "warned": warned, "failed": failed,
        "tool_pass_rate": round(tool_pass / len(results) * 100),
        "total_dups": sum(r["duplicates"] for r in results),
        "empty_answers": sum(1 for r in results if r["empty_answer"]),
        "judge_errors": sum(1 for r in results if r["judge"]["is_error"]),
        "avg_elapsed": round(sum(r["elapsed"] for r in results) / len(results), 1),
        "accuracy": _avg_judge(results, "accuracy"),
        "completeness": _avg_judge(results, "completeness"),
        "grounding": _avg_judge(results, "grounding"),
        "helpfulness": _avg_judge(results, "helpfulness"),
        "overall": _avg_judge(results, "overall"),
    }


def _delta(cur: float | int, prev: float | int | None) -> str:
    if prev is None:
        return "—"
    diff = round(float(cur) - float(prev), 2)
    return f"{'+' if diff >= 0 else ''}{diff}"


# ── MD 생성 ────────────────────────────────────────────────────────────────

def _build_md(round_n: int, results: list[dict], prev_results: list[dict] | None) -> str:
    cur = _summary(results)
    prev = _summary(prev_results) if prev_results else None

    lines: list[str] = [
        f"# 평가 라운드 {round_n} — {date.today()}",
        "",
        "## 1. 이번 라운드 변경",
        "*(직접 기입 — 라운드 실행 후 개선 내용 추가)*",
        "",
        "| # | 카테고리 | 변경 내용 | 파일 | 개선 차원 |",
        "|---|---------|----------|------|---------|",
        "| — | — | (Round 0 baseline, 변경 없음) | — | — |" if round_n == 0 else "| 1 | | | | |",
        "",
        "## 2. 점수 요약",
        "",
        "| 차원 | 이번 | 이전 | 델타 |",
        "|------|------|------|------|",
    ]
    for dim in ("accuracy", "completeness", "grounding", "helpfulness", "overall"):
        c = cur[dim]
        p = prev[dim] if prev else None
        lines.append(f"| {dim} | {c} | {p or '—'} | {_delta(c, p)} |")
    lines += [
        "",
        "| 지표 | 이번 | 이전 | 델타 |",
        "|------|------|------|------|",
    ]
    for key, label in [
        ("tool_pass_rate", "도구 통과율(%)"),
        ("total_dups", "중복 호출"),
        ("empty_answers", "빈 답변"),
        ("judge_errors", "judge_error"),
        ("avg_elapsed", "평균 응답(s)"),
    ]:
        c = cur[key]
        p = prev[key] if prev else None
        lines.append(f"| {label} | {c} | {p or '—'} | {_delta(c, p)} |")

    # 쿼리별 결과
    lines += ["", "## 3. 쿼리별 결과", "",
              "| ID | 유형 | answerable | 호출 도구 | 도구판정 | judge | 중복 | 회귀 | 판정 |",
              "|----|------|-----------|----------|---------|-------|------|------|------|"]

    prev_map = {r["id"]: r for r in prev_results} if prev_results else {}
    for r in results:
        prev_r = prev_map.get(r["id"])
        regression = ""
        if prev_r:
            was_ok = prev_r["verdict"] in ("✅", "⚠️")
            now_fail = r["verdict"] == "❌"
            regression = "🔴 회귀" if (was_ok and now_fail) else ""
        tools_str = ", ".join(r["tool_names"]) or "(없음)"
        j = r["judge"]
        judge_str = str(j["overall"]) if not j["is_error"] else "ERR"
        if j["is_empty"]:
            judge_str = "EMPTY"
        ans_str = "✅" if r["answerable"] else "❌"
        tool_str = "✅" if r["tool_ok"] else f"❌ {r['tool_note']}"
        lines.append(
            f"| {r['id']} | {_TYPE_KO.get(r['type'], r['type'])} | {ans_str} | "
            f"{tools_str} | {tool_str} | {judge_str} | {r['duplicates']} | {regression} | {r['verdict']} |"
        )

    # 회귀 분석
    regressions = [
        r for r in results
        if prev_map.get(r["id"]) and
        prev_map[r["id"]]["verdict"] in ("✅", "⚠️") and
        r["verdict"] == "❌"
    ]
    lines += ["", "## 4. 회귀 분석", ""]
    if regressions:
        for r in regressions:
            lines.append(f"- **{r['id']}**: {r['query'][:50]}  →  미호출: {r['tool_note']}")
    else:
        lines.append("신규 회귀 없음.")

    # 근본 원인 분석
    lines += ["", "## 5. 근본 원인 분석 (Claude 직접 기입)", "",
              "*(이 섹션은 실행 후 Claude가 직접 분석 내용을 기입합니다.)*", ""]

    # 다음 라운드 후보
    lines += ["", "## 6. 다음 라운드 후보", "",
              "*(분석 후 개선 후보를 선정해 기입. 회귀 해소 최우선.)*", ""]
    lines.append("- [ ] (후보 1)")
    lines.append("- [ ] (후보 2)")
    lines.append("- [ ] (후보 3)")

    # judge_error / 이상 케이스
    errors = [r for r in results if r["judge"]["is_error"]]
    empties = [r for r in results if r["empty_answer"]]
    lines += ["", "## 7. judge_error / empty_answer / 이상 케이스", ""]
    if errors:
        for r in errors:
            lines.append(f"- judge_error: **{r['id']}** — {r['judge']['error_msg']}")
    if empties:
        for r in empties:
            lines.append(f"- empty_answer: **{r['id']}** — 빈 답변 (B1 버그 후보)")
    if not errors and not empties:
        lines.append("없음.")

    return "\n".join(lines) + "\n"


# ── 저장 ──────────────────────────────────────────────────────────────────

def save_round(round_n: int, results: list[dict], prev_results: list[dict] | None = None) -> None:
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    md = _build_md(round_n, results, prev_results)
    (EVAL_DIR / f"round-{round_n}.md").write_text(md, encoding="utf-8")

    payload = {
        "round": round_n,
        "date": str(date.today()),
        "summary": _summary(results),
        "results": results,
    }
    (EVAL_DIR / f"round-{round_n}.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def update_score_trend(round_n: int, results: list[dict]) -> None:
    trend_path = EVAL_DIR / "score-trend.md"
    s = _summary(results)
    row = (
        f"| {round_n} | {date.today()} | {s['overall']} | "
        f"{s['accuracy']} | {s['completeness']} | {s['grounding']} | {s['helpfulness']} | "
        f"{s['tool_pass_rate']}% | {s['total_dups']} | {s['empty_answers']} |"
    )

    if not trend_path.exists():
        header = (
            "# 점수 추이\n\n"
            "| 라운드 | 날짜 | overall | accuracy | completeness | grounding | helpfulness | 도구통과율 | 중복 | 빈답변 |\n"
            "|--------|------|---------|----------|-------------|-----------|------------|---------|------|------|\n"
        )
        trend_path.write_text(header + row + "\n", encoding="utf-8")
    else:
        content = trend_path.read_text(encoding="utf-8")
        trend_path.write_text(content + row + "\n", encoding="utf-8")
