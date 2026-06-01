from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from config import DATA_PATH


def chunk_id(record: dict[str, Any]) -> str:
    return f"{record['url_hash']}_{record['chunk_index']}"


def load_records(path: str | Path = DATA_PATH) -> list[dict[str, Any]]:
    data_path = Path(path)
    if not data_path.exists():
        raise FileNotFoundError(f"enriched data not found: {data_path}")

    records: list[dict[str, Any]] = []
    with data_path.open("r", encoding="utf-8") as fp:
        for line_number, line in enumerate(fp, start=1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSONL at {data_path}:{line_number}") from exc
            records.append(record)
    return records


def key_facts_json(record: dict[str, Any]) -> str:
    return json.dumps(record.get("key_facts") or [], ensure_ascii=False)


def parse_key_facts(value: str | None) -> list[dict[str, str]]:
    if not value:
        return []
    try:
        facts = json.loads(value)
    except json.JSONDecodeError:
        return []
    return facts if isinstance(facts, list) else []


def key_facts_to_text(facts: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for fact in facts:
        key = str(fact.get("key", "")).strip()
        value = str(fact.get("value", "")).strip()
        if key and value:
            parts.append(f"{key}: {value}")
    return "; ".join(parts)


def metadata_for_record(record: dict[str, Any]) -> dict[str, str | int]:
    return {
        "url_hash": str(record.get("url_hash", "")),
        "chunk_index": int(record.get("chunk_index", 0)),
        "chunk_total": int(record.get("chunk_total", 1)),
        "topic": str(record.get("topic", "")),
        "title": str(record.get("title", "")),
        "url": str(record.get("url", "")),
        "key_facts_json": key_facts_json(record),
        "fetched_at": str(record.get("fetched_at", "")),
        "enriched_at": str(record.get("enriched_at", "")),
    }
