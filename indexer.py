from __future__ import annotations

import sys
from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaSettings
from langchain_chroma import Chroma
from langchain_core.documents import Document

from config import CHROMA_PATH, DATA_PATH, DOC_COLLECTION, QUESTION_COLLECTION
from data_utils import chunk_id, load_records, metadata_for_record
from vector_store import get_embeddings

_BATCH_SIZE = 500


def _add_in_batches(store: Chroma, docs: list[Document], ids: list[str]) -> None:
    total = len(docs)
    for start in range(0, total, _BATCH_SIZE):
        end = min(start + _BATCH_SIZE, total)
        store.add_documents(docs[start:end], ids=ids[start:end])
        print(f"  {end}/{total}", end="\r", flush=True)
    print()


def build_index(data_path: str | Path = DATA_PATH) -> dict[str, int]:
    embeddings = get_embeddings()
    records = load_records(data_path)
    print(f"Loaded {len(records)} records from {data_path}")

    client = chromadb.PersistentClient(
        path=str(CHROMA_PATH),
        settings=ChromaSettings(anonymized_telemetry=False),
    )
    for name in (DOC_COLLECTION, QUESTION_COLLECTION):
        try:
            client.delete_collection(name)
            print(f"Deleted existing collection: {name}")
        except Exception:
            pass

    doc_docs: list[Document] = []
    doc_ids: list[str] = []
    q_docs: list[Document] = []
    q_ids: list[str] = []

    for rec in records:
        meta = metadata_for_record(rec)
        cid = chunk_id(rec)
        meta["doc_id"] = cid

        doc_docs.append(Document(page_content=rec["clean_text"], metadata=meta))
        doc_ids.append(cid)

        for i, question in enumerate(rec.get("expected_questions", [])):
            q_docs.append(Document(
                page_content=question,
                metadata={**meta, "question_index": i},
            ))
            q_ids.append(f"{cid}_{i}")

    # 동일 client 인스턴스 재사용 — 다른 settings로 중복 열기 방지
    print(f"Indexing {len(doc_docs)} documents → {DOC_COLLECTION} ...")
    doc_store = Chroma(
        client=client,
        embedding_function=embeddings,
        collection_name=DOC_COLLECTION,
        collection_metadata={"hnsw:space": "cosine"},
    )
    _add_in_batches(doc_store, doc_docs, doc_ids)

    print(f"Indexing {len(q_docs)} questions → {QUESTION_COLLECTION} ...")
    q_store = Chroma(
        client=client,
        embedding_function=embeddings,
        collection_name=QUESTION_COLLECTION,
        collection_metadata={"hnsw:space": "cosine"},
    )
    _add_in_batches(q_store, q_docs, q_ids)

    return {"doc_count": len(doc_docs), "question_count": len(q_docs)}


if __name__ == "__main__":
    data_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DATA_PATH
    result = build_index(data_path)
    print(f"\nDone: {result['doc_count']} docs, {result['question_count']} questions indexed.")
