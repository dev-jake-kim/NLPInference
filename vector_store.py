from __future__ import annotations

from functools import lru_cache
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings
from langchain_chroma import Chroma
from langchain_core.callbacks.manager import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langchain_huggingface import HuggingFaceEmbeddings
from pydantic import ConfigDict

from config import (
    CHROMA_PATH,
    DOC_COLLECTION,
    EMBEDDING_BATCH_SIZE,
    EMBEDDING_MODEL_NAME,
    QUESTION_COLLECTION,
)


@lru_cache(maxsize=1)
def get_embeddings() -> HuggingFaceEmbeddings:
    return HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL_NAME,
        model_kwargs={"device": "cuda"},
        encode_kwargs={
            "normalize_embeddings": True,
            "batch_size": EMBEDDING_BATCH_SIZE,
        },
    )


@lru_cache(maxsize=1)
def _get_stores() -> tuple[Chroma, Chroma]:
    embeddings = get_embeddings()
    doc_store = Chroma(
        embedding_function=embeddings,
        collection_name=DOC_COLLECTION,
        persist_directory=str(CHROMA_PATH),
    )
    question_store = Chroma(
        embedding_function=embeddings,
        collection_name=QUESTION_COLLECTION,
        persist_directory=str(CHROMA_PATH),
    )
    return doc_store, question_store


class HybridChromaRetriever(BaseRetriever):
    """doc_store + question_store를 병합, doc_id 기준 중복 제거 후 score 순 반환."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    doc_store: Any
    question_store: Any
    k: int = 5
    topic: str | None = None

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun
    ) -> list[Document]:
        search_kwargs: dict[str, Any] = {"k": self.k}
        if self.topic:
            search_kwargs["filter"] = {"topic": self.topic}

        merged: dict[str, tuple[Document, float]] = {}

        # 1) doc_store 직접 검색
        for doc, score in self.doc_store.similarity_search_with_relevance_scores(
            query, **search_kwargs
        ):
            doc_id = doc.metadata.get("doc_id", "")
            if doc_id:
                merged[doc_id] = (doc, score)

        # 2) question_store 검색 → doc_id 수집 (score_map이 중복 제거)
        score_map: dict[str, float] = {}
        for q_doc, score in self.question_store.similarity_search_with_relevance_scores(
            query, **search_kwargs
        ):
            doc_id = q_doc.metadata.get("doc_id", "")
            if not doc_id:
                continue
            existing = merged.get(doc_id)
            if existing is None or score > existing[1]:
                score_map[doc_id] = max(score, score_map.get(doc_id, 0.0))

        ids_to_fetch = list(score_map.keys())  # dict 키 → 중복 없음

        # 3) doc_id로 원본 문서 fetch
        if ids_to_fetch:
            raw = self.doc_store._collection.get(
                ids=ids_to_fetch,
                include=["documents", "metadatas"],
            )
            for doc_id, content, meta in zip(
                raw.get("ids", []),
                raw.get("documents", []),
                raw.get("metadatas", []),
            ):
                score = score_map.get(doc_id, 0.0)
                merged[doc_id] = (Document(page_content=content, metadata=meta or {}), score)

        sorted_hits = sorted(merged.values(), key=lambda x: x[1], reverse=True)
        return [doc for doc, _ in sorted_hits[: self.k]]


def get_hybrid_retriever(top_k: int = 5, topic: str | None = None) -> HybridChromaRetriever:
    doc_store, question_store = _get_stores()
    return HybridChromaRetriever(
        doc_store=doc_store,
        question_store=question_store,
        k=top_k,
        topic=topic,
    )
