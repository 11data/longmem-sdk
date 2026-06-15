"""longmem-langchain mapping + save helper — no langchain, no network."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import longmem_langchain as ll  # noqa: E402


def test_hit_to_document_parts_promotes_fields_and_keeps_metadata():
    hit = {"id": "m1", "text": "Alex prefers dark mode", "score": 0.91,
           "category": "preference", "importance": 0.8, "source": "sdk",
           "collection": "prefs", "created_at": "2026-01-01",
           "metadata": {"app": "vault"}}
    content, md = ll.hit_to_document_parts(hit)
    assert content == "Alex prefers dark mode"
    assert md["id"] == "m1" and md["score"] == 0.91 and md["collection"] == "prefs"
    assert md["memory_metadata"] == {"app": "vault"}  # nested, never collides
    assert "text" not in md


def test_hit_handles_missing_optional_fields():
    content, md = ll.hit_to_document_parts({"text": "bare"})
    assert content == "bare"
    assert "memory_metadata" not in md  # empty/absent metadata omitted
    assert md == {}


def test_hits_to_document_parts_list():
    parts = ll.hits_to_document_parts([{"text": "a", "id": "1"}, {"text": "b", "id": "2"}])
    assert [p[0] for p in parts] == ["a", "b"]
    assert parts[0][1]["id"] == "1"


def test_save_memory_routes_through_remember():
    calls = []

    class FakeClient:
        def remember(self, content, collection="default", sync=True):
            calls.append((content, collection, sync))
            return {"created": 1}

    out = ll.save_memory(FakeClient(), "we picked usage pricing", collection="decisions")
    assert out == {"created": 1}
    assert calls == [("we picked usage pricing", "decisions", True)]


def test_make_retriever_without_langchain_raises_clear_error():
    # langchain-core is not installed in CI/dev; the factory must explain the extra.
    import pytest
    with pytest.raises(ImportError, match="langchain-core"):
        ll.make_retriever(object(), collection="x")
