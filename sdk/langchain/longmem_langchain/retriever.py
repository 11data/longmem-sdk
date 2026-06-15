"""LangChain adapter for LongMem (WS5).

A ``LongMemRetriever`` (a LangChain ``BaseRetriever``) backed by the LongMem Python SDK,
plus a ``save_memory`` helper that routes through ``/remember`` so writes get graph
extraction. langchain_core is a SOFT dependency — imported lazily so the rest of the
package (and its tests) work without langchain installed.
"""

from __future__ import annotations

from typing import Any

from .mapping import hit_to_document_parts


def _require_langchain():
    try:
        from langchain_core.documents import Document
        from langchain_core.retrievers import BaseRetriever
    except ImportError as exc:  # pragma: no cover - exercised only without the extra
        raise ImportError(
            "LongMemRetriever needs langchain-core. Install the extra: "
            "pip install 'longmem-langchain[langchain]'"
        ) from exc
    return Document, BaseRetriever


def make_retriever(client: Any, *, collection: str | None = None, k: int = 5,
                   mode: str = "hybrid", min_score: float = 0.3,
                   container_tag: str | None = None):
    """Build a LongMemRetriever over a LongMem SDK ``client`` (longmem.Longmem).

    Defined as a factory so the BaseRetriever subclass is created only when langchain is
    present — keeping import of this module dependency-free."""
    Document, BaseRetriever = _require_langchain()

    class LongMemRetriever(BaseRetriever):
        lm_client: Any = client
        lm_collection: str | None = collection
        lm_k: int = k
        lm_mode: str = mode
        lm_min_score: float = min_score
        lm_container_tag: str | None = container_tag

        class Config:
            arbitrary_types_allowed = True

        def _get_relevant_documents(self, query: str, *, run_manager=None):  # noqa: ARG002
            hits = self.lm_client.search(
                query, collection=self.lm_collection, limit=self.lm_k,
                mode=self.lm_mode, min_score=self.lm_min_score,
                container_tag=self.lm_container_tag,
            )
            docs = []
            for h in hits:
                content, metadata = hit_to_document_parts(h)
                docs.append(Document(page_content=content, metadata=metadata))
            return docs

    return LongMemRetriever()


def save_memory(client: Any, content: str, *, collection: str = "default", sync: bool = True) -> dict:
    """Persist a conversation turn / fact into LongMem with graph extraction."""
    return client.remember(content, collection=collection, sync=sync)
