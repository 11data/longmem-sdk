"""Pure LongMem -> LangChain mapping (no langchain, no network — unit-testable).

Kept dependency-free, mirroring the connectors map.py/pipeline.py split: this module
shapes a LongMem search hit into the (page_content, metadata) pair a LangChain
``Document`` is built from. The thin adapter in ``retriever.py`` imports langchain only
when actually used.
"""

from __future__ import annotations

# metadata keys we lift out of the hit into the Document metadata (besides nested meta)
_PROMOTE = ("id", "score", "category", "importance", "source", "collection", "created_at")


def hit_to_document_parts(hit: dict) -> tuple[str, dict]:
    """Return (page_content, metadata) for one LongMem search hit.

    page_content is the memory text; metadata carries the hit's identifiers/score plus
    the memory's own ``metadata`` dict flattened under a ``memory_metadata`` key (so it
    never collides with the promoted fields)."""
    text = hit.get("text") or ""
    md: dict = {k: hit[k] for k in _PROMOTE if k in hit and hit[k] is not None}
    if isinstance(hit.get("metadata"), dict) and hit["metadata"]:
        md["memory_metadata"] = hit["metadata"]
    return text, md


def hits_to_document_parts(hits: list[dict]) -> list[tuple[str, dict]]:
    """Map a list of LongMem hits to (page_content, metadata) pairs."""
    return [hit_to_document_parts(h) for h in hits]
