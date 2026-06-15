"""Unit tests for the LongMem Python SDK — transport mocked, no network."""

import json

import pytest

import longmem.client as client_mod
from longmem import Longmem, LongmemAPIError, LongmemError


@pytest.fixture
def calls(monkeypatch):
    """Capture outbound requests and script the response. Returns a list that each
    request appends (url, method, headers, body) to; set `calls.response`."""
    class Captured(list):
        response = (200, {})

    captured = Captured()

    def fake_http(url, method, headers, payload, timeout):
        body = json.loads(payload.decode()) if payload else None
        captured.append({"url": url, "method": method, "headers": headers, "body": body})
        status, resp = captured.response
        text = json.dumps(resp) if not isinstance(resp, str) else resp
        return status, text, None  # (status, body, retry_after)

    monkeypatch.setattr(client_mod, "_http", fake_http)
    captured.response = (200, {})
    return captured


def test_requires_api_key(monkeypatch):
    monkeypatch.delenv("LONGMEM_API_KEY", raising=False)
    with pytest.raises(LongmemError):
        Longmem()


def test_reads_env_key_and_base(monkeypatch):
    monkeypatch.setenv("LONGMEM_API_KEY", "mv_test")
    monkeypatch.setenv("LONGMEM_BASE_URL", "https://dev.longmem.dev/")
    c = Longmem()
    assert c.api_key == "mv_test"
    assert c.base_url == "https://dev.longmem.dev"  # trailing slash stripped


def test_add_posts_to_collection(calls):
    calls.response = (201, {"id": "m1", "text": "hi", "importance": 0.7,
                            "category": "other", "source": "sdk", "metadata": {},
                            "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z"})
    c = Longmem(api_key="mv_x")
    rec = c.add("hi", collection="prefs", importance=0.9)
    req = calls[0]
    assert req["method"] == "POST"
    assert req["url"] == "https://longmem.dev/v1/memory/collections/prefs/memories"
    assert req["headers"]["Authorization"] == "Bearer mv_x"
    assert req["body"]["text"] == "hi" and req["body"]["importance"] == 0.9
    assert rec["id"] == "m1"


def test_add_many_posts_to_bulk_with_strings_and_dicts(calls):
    calls.response = (201, {"created": 2, "ids": ["a", "b"]})
    c = Longmem(api_key="mv_x")
    out = c.add_many(["first", {"text": "second", "metadata": {"k": "v"}, "importance": 0.9}],
                     collection="imp", container_tag="user-1")
    assert len(calls) == 1
    req = calls[0]
    assert req["method"] == "POST"
    assert req["url"] == "https://longmem.dev/v1/memory/collections/imp/memories/bulk"
    assert isinstance(req["body"], list) and len(req["body"]) == 2
    # string item -> defaults applied; dict item -> its fields preserved
    assert req["body"][0] == {"text": "first", "importance": 0.7, "category": "other",
                              "source": "sdk", "metadata": {}, "container_tag": "user-1"}
    assert req["body"][1]["text"] == "second" and req["body"][1]["importance"] == 0.9
    assert req["body"][1]["metadata"] == {"k": "v"} and req["body"][1]["container_tag"] == "user-1"
    assert out == {"created": 2, "ids": ["a", "b"]}


def test_add_many_chunks_over_100(calls):
    calls.response = (201, {"created": 100, "ids": ["x"] * 100})
    c = Longmem(api_key="mv_x")
    out = c.add_many([f"item {i}" for i in range(250)], collection="big")
    # 250 items -> chunks of 100,100,50 -> 3 bulk calls
    assert len(calls) == 3
    assert all(call["url"].endswith("/memories/bulk") for call in calls)
    assert [len(call["body"]) for call in calls] == [100, 100, 50]
    assert out["created"] == 300  # response stubbed at 100/chunk * 3 (count is best-effort)


def test_add_many_rejects_dict_without_text(calls):
    c = Longmem(api_key="mv_x")
    with pytest.raises(LongmemError):
        c.add_many([{"metadata": {"k": "v"}}])


def test_search_scoped_vs_all(calls):
    calls.response = (200, {"results": [{"id": "m1", "text": "dark mode", "score": 0.91,
                                         "category": "other", "importance": 0.7, "source": "sdk",
                                         "metadata": {}, "created_at": "2026-01-01T00:00:00Z"}]})
    c = Longmem(api_key="mv_x")

    hits = c.search("theme?", collection="prefs")
    assert calls[-1]["url"].endswith("/collections/prefs/search")
    assert hits[0]["text"] == "dark mode"

    c.search("theme?")  # no collection → tenant-wide
    assert calls[-1]["url"].endswith("/v1/memory/search")
    assert calls[-1]["body"]["mode"] == "hybrid"


def test_remember_and_profile_and_collections(calls):
    c = Longmem(api_key="mv_x")

    calls.response = (200, {"stored": 2})
    c.remember("Alex moved from Google to Stripe", collection="people")
    assert calls[-1]["url"].endswith("/collections/people/remember?sync=true")  # sync default
    assert calls[-1]["body"]["content"].startswith("Alex")

    c.remember("Background fact", collection="people", sync=False)
    assert calls[-1]["url"].endswith("/collections/people/remember")  # async → no sync flag

    calls.response = (200, {"summary": "Alex works at Stripe."})
    prof = c.profile("people")
    assert calls[-1]["method"] == "GET" and prof["summary"]

    calls.response = (200, [{"name": "people", "memory_count": 3}])
    cols = c.collections()
    assert cols[0]["name"] == "people"


def test_api_error_raises_with_status(calls):
    calls.response = (403, {"detail": "This API key is read-only; writes are not allowed."})
    c = Longmem(api_key="mv_ro")
    with pytest.raises(LongmemAPIError) as ei:
        c.add("nope")
    assert ei.value.status == 403
    assert "read-only" in str(ei.value)

def test_update_sends_patch_with_only_set_fields(calls):
    calls.response = (200, {"id": "m1", "text": "new", "importance": 0.7,
                            "category": "note", "source": "sdk", "metadata": {},
                            "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z"})
    c = Longmem(api_key="mv_x")
    rec = c.update("m1", collection="notes", text="new")
    req = calls[-1]
    assert req["method"] == "PATCH"
    assert req["url"].endswith("/collections/notes/memories/m1")
    assert req["body"] == {"text": "new"}  # only the set field
    assert rec["text"] == "new"

    import pytest as _pytest
    with _pytest.raises(LongmemError):
        c.update("m1")  # nothing to change


def test_list_memories(calls):
    calls.response = (200, [{"id": "m1", "text": "a"}, {"id": "m2", "text": "b"}])
    c = Longmem(api_key="mv_x")
    out = c.list_memories(collection="notes", limit=10, offset=5, include_archived=True)
    req = calls[-1]
    assert req["method"] == "GET"
    assert req["url"].endswith("/collections/notes/memories?limit=10&offset=5&include_archived=true")
    assert len(out) == 2 and out[0]["id"] == "m1"


def test_move_memory(calls):
    calls.response = (200, {"moved": True})
    c = Longmem(api_key="mv_x")
    out = c.move("m1", collection="notes", to_collection="archive")
    req = calls[-1]
    assert req["method"] == "POST"
    assert req["url"].endswith("/collections/notes/memories/m1/move")
    assert req["body"] == {"to_collection": "archive"} and out["moved"] is True


# ── transient-error retry ─────────────────────────────────────────────────────
@pytest.fixture
def no_sleep(monkeypatch):
    """Make backoff instant so retry tests don't actually wait."""
    slept = []
    monkeypatch.setattr(client_mod, "_sleep", lambda s: slept.append(s))
    return slept


def _seq_http(monkeypatch, responses):
    """Monkeypatch _http to return queued (status, body, retry_after) tuples in order;
    returns a counter list of attempts."""
    seq = list(responses)
    calls = []

    def fake_http(url, method, headers, payload, timeout):
        calls.append(url)
        status, body, ra = seq[min(len(calls) - 1, len(seq) - 1)]
        text = body if isinstance(body, str) else json.dumps(body)
        return status, text, ra

    monkeypatch.setattr(client_mod, "_http", fake_http)
    return calls


def test_retries_on_503_then_succeeds(monkeypatch, no_sleep):
    calls = _seq_http(monkeypatch, [(503, {"detail": "busy"}, None),
                                    (200, {"results": []}, None)])
    c = Longmem(api_key="mv_x")  # default max_retries=2
    c.search("hi")
    assert len(calls) == 2          # one retry, then success
    assert len(no_sleep) == 1       # backed off once


def test_retry_honors_retry_after(monkeypatch, no_sleep):
    _seq_http(monkeypatch, [(429, {"detail": "slow down"}, 3.0), (200, {"results": []}, None)])
    c = Longmem(api_key="mv_x", backoff_base=0.5, backoff_cap=8.0)
    c.search("hi")
    assert no_sleep == [3.0]        # used the Retry-After value, not exp backoff


def test_retry_gives_up_and_raises_after_max(monkeypatch, no_sleep):
    calls = _seq_http(monkeypatch, [(503, {"detail": "down"}, None)])
    c = Longmem(api_key="mv_x", max_retries=2)
    with pytest.raises(LongmemAPIError) as ei:
        c.add("x")
    assert ei.value.status == 503
    assert len(calls) == 3          # initial + 2 retries
    assert len(no_sleep) == 2


def test_no_retry_when_disabled(monkeypatch, no_sleep):
    calls = _seq_http(monkeypatch, [(503, {"detail": "down"}, None)])
    c = Longmem(api_key="mv_x", max_retries=0)
    with pytest.raises(LongmemAPIError):
        c.add("x")
    assert len(calls) == 1 and no_sleep == []


def test_4xx_not_retried(monkeypatch, no_sleep):
    calls = _seq_http(monkeypatch, [(403, {"detail": "read-only"}, None)])
    c = Longmem(api_key="mv_x")
    with pytest.raises(LongmemAPIError):
        c.add("x")
    assert len(calls) == 1 and no_sleep == []   # 403 is terminal, no retry


def test_retries_on_network_error(monkeypatch, no_sleep):
    calls = []

    def flaky(url, method, headers, payload, timeout):
        calls.append(url)
        if len(calls) == 1:
            raise LongmemError("Could not reach LongMem: timed out")
        return 200, json.dumps({"results": []}), None

    monkeypatch.setattr(client_mod, "_http", flaky)
    c = Longmem(api_key="mv_x")
    c.search("hi")
    assert len(calls) == 2 and len(no_sleep) == 1


# ── get / delete / forget / delete_collection ─────────────────────────────────
def test_get_memory(calls):
    calls.response = (200, {"id": "m1", "text": "hi"})
    c = Longmem(api_key="mv_x")
    rec = c.get("m1", collection="notes")
    assert calls[-1]["method"] == "GET"
    assert calls[-1]["url"].endswith("/v1/memory/collections/notes/memories/m1")
    assert rec["id"] == "m1"


def test_delete_memory(calls):
    calls.response = (204, "")
    c = Longmem(api_key="mv_x")
    out = c.delete("m1", collection="notes")
    assert calls[-1]["method"] == "DELETE"
    assert calls[-1]["url"].endswith("/collections/notes/memories/m1")
    assert out == {}


def test_delete_collection(calls):
    calls.response = (204, "")
    c = Longmem(api_key="mv_x")
    out = c.delete_collection("notes")
    assert calls[-1]["method"] == "DELETE"
    assert calls[-1]["url"].endswith("/v1/memory/collections/notes")
    assert out == {}


def test_forget(calls):
    calls.response = (200, {"deleted": 3})
    c = Longmem(api_key="mv_x")
    out = c.forget("project Icarus", collection="notes", min_score=0.6, limit=5)
    req = calls[-1]
    assert req["method"] == "POST" and req["url"].endswith("/collections/notes/forget")
    assert req["body"] == {"query": "project Icarus", "min_score": 0.6, "limit": 5}
    assert out == {"deleted": 3}


# ── intelligent memory ─────────────────────────────────────────────────────────
def test_related(calls):
    calls.response = (200, {"results": [{"id": "m2", "text": "near", "score": 0.8}]})
    c = Longmem(api_key="mv_x")
    out = c.related("m1", collection="notes", limit=3, min_score=0.5)
    req = calls[-1]
    assert req["method"] == "GET"
    assert req["url"].endswith("/collections/notes/memories/m1/related?limit=3&min_score=0.5")
    assert out[0]["id"] == "m2"


def test_dedup(calls):
    calls.response = (200, {"clusters": [], "duplicate_count": 0, "deleted": 0, "dry_run": False})
    c = Longmem(api_key="mv_x")
    out = c.dedup(collection="notes", threshold=0.9, dry_run=False)
    req = calls[-1]
    assert req["method"] == "POST" and req["url"].endswith("/collections/notes/dedup")
    assert req["body"] == {"threshold": 0.9, "dry_run": False}
    assert out["deleted"] == 0


def test_contradictions(calls):
    calls.response = (200, {"contradictions": [{"relation": "updates"}]})
    c = Longmem(api_key="mv_x")
    out = c.contradictions(collection="notes", limit=50)
    req = calls[-1]
    assert req["method"] == "GET" and req["url"].endswith("/collections/notes/contradictions?limit=50")
    assert out[0]["relation"] == "updates"


def test_pin(calls):
    calls.response = (200, {"id": "m1", "pinned": True})
    c = Longmem(api_key="mv_x")
    out = c.pin("m1", collection="notes", pinned=True)
    req = calls[-1]
    assert req["method"] == "POST" and req["url"].endswith("/collections/notes/memories/m1/pin")
    assert req["body"] == {"pinned": True} and out["pinned"] is True


def test_archive(calls):
    calls.response = (200, {"id": "m1", "archived": True})
    c = Longmem(api_key="mv_x")
    out = c.archive("m1", collection="notes")
    req = calls[-1]
    assert req["method"] == "POST" and req["url"].endswith("/collections/notes/memories/m1/archive")
    assert req["body"] == {"archived": True} and out["archived"] is True


def test_archive_stale(calls):
    calls.response = (200, {"would_archive": 4, "archived": 0, "dry_run": True})
    c = Longmem(api_key="mv_x")
    out = c.archive_stale(collection="notes", older_than_days=30)
    req = calls[-1]
    assert req["method"] == "POST" and req["url"].endswith("/collections/notes/archive-stale")
    assert req["body"] == {"older_than_days": 30, "dry_run": True}
    assert out["would_archive"] == 4


def test_health(calls):
    calls.response = (200, {"exists": True, "total": 10, "stale": 2, "supersessions": 1,
                            "needs_attention": 3})
    c = Longmem(api_key="mv_x")
    out = c.health(collection="notes", stale_days=30)
    req = calls[-1]
    assert req["method"] == "GET" and req["url"].endswith("/collections/notes/health?stale_days=30")
    assert out["total"] == 10 and out["needs_attention"] == 3


def test_summary(calls):
    calls.response = (200, {"collection": "board", "summary": "Revenue up.", "themes": ["revenue"],
                            "based_on": 3, "generated_at": "2026-06-14T00:00:00Z"})
    c = Longmem(api_key="mv_x")
    out = c.summary(collection="board", limit=20)
    req = calls[-1]
    assert req["method"] == "GET" and req["url"].endswith("/collections/board/summary?limit=20")
    assert out["summary"] == "Revenue up." and out["themes"] == ["revenue"] and out["based_on"] == 3


# ── managed connectors ─────────────────────────────────────────────────────────
def test_create_connection(calls):
    calls.response = (201, {"id": "c1", "provider": "notion", "status": "active"})
    c = Longmem(api_key="mv_x")
    out = c.create_connection("notion", name="docs", collection="kb",
                              config={"database_id": "db1"}, credentials={"token": "secret"})
    req = calls[-1]
    assert req["method"] == "POST" and req["url"].endswith("/v1/memory/connections")
    assert req["body"]["provider"] == "notion" and req["body"]["collection"] == "kb"
    assert req["body"]["config"] == {"database_id": "db1"}
    assert req["body"]["credentials"] == {"token": "secret"} and req["body"]["name"] == "docs"
    assert out["id"] == "c1"


def test_list_and_get_connection(calls):
    c = Longmem(api_key="mv_x")
    calls.response = (200, [{"id": "c1", "provider": "slack"}])
    lst = c.list_connections()
    assert calls[-1]["method"] == "GET" and calls[-1]["url"].endswith("/v1/memory/connections")
    assert lst[0]["id"] == "c1"

    calls.response = (200, {"id": "c1", "provider": "slack"})
    one = c.get_connection("c1")
    assert calls[-1]["url"].endswith("/v1/memory/connections/c1") and one["provider"] == "slack"


def test_sync_and_runs_and_delete_connection(calls):
    c = Longmem(api_key="mv_x")
    calls.response = (200, {"synced": 3, "cursor": "x", "status": "active"})
    s = c.sync_connection("c1")
    assert calls[-1]["method"] == "POST" and calls[-1]["url"].endswith("/v1/memory/connections/c1/sync")
    assert s["synced"] == 3

    calls.response = (200, [{"id": "r1", "status": "active", "synced_count": 3}])
    runs = c.connection_runs("c1", limit=5)
    assert calls[-1]["url"].endswith("/v1/memory/connections/c1/runs?limit=5")
    assert runs[0]["status"] == "active"

    calls.response = (204, "")
    out = c.delete_connection("c1")
    assert calls[-1]["method"] == "DELETE" and calls[-1]["url"].endswith("/v1/memory/connections/c1")
    assert out == {}


def test_connector_health_and_status(calls):
    c = Longmem(api_key="mv_admin")
    calls.response = (200, [{"provider": "slack", "runs": 4, "errors": 1, "last_run": "2026-06-14T00:00:00Z"}])
    health = c.connector_health(hours=48)
    assert calls[-1]["method"] == "GET" and calls[-1]["url"].endswith("/v1/memory/admin/connectors?hours=48")
    assert health[0]["provider"] == "slack" and health[0]["errors"] == 1

    calls.response = (200, [{"status": "active", "n": 5}, {"status": "paused", "n": 2}])
    status = c.connector_status()
    assert calls[-1]["url"].endswith("/v1/memory/admin/connectors/status")
    by = {r["status"]: r["n"] for r in status}
    assert by["paused"] == 2


def test_admin_memory_health(calls):
    c = Longmem(api_key="mv_admin")
    calls.response = (200, {"total": 100, "current": 90, "archived": 5, "stale": 8,
                            "expired": 2, "supersessions": 3, "needs_attention": 13})
    out = c.admin_memory_health()
    assert calls[-1]["method"] == "GET" and calls[-1]["url"].endswith("/v1/memory/admin/memory-health")
    assert out["total"] == 100 and out["needs_attention"] == 13


def test_export_and_import(calls):
    c = Longmem(api_key="mv_admin")
    calls.response = (200, {"tenant": {"name": "acme"}, "collections": [], "memories": [{"text": "a"}],
                            "exported_at": "2026-06-14T00:00:00Z", "truncated": False})
    dump = c.export_account()
    assert calls[-1]["method"] == "GET" and calls[-1]["url"].endswith("/v1/memory/admin/export")
    assert dump["memories"][0]["text"] == "a"

    calls.response = (200, {"imported": 1, "skipped": 0, "collections": ["restored"]})
    out = c.import_memories(dump["memories"], into_collection="restored")
    req = calls[-1]
    assert req["method"] == "POST" and req["url"].endswith("/v1/memory/admin/import")
    assert req["body"]["into_collection"] == "restored" and req["body"]["memories"][0]["text"] == "a"
    assert out["imported"] == 1 and out["collections"] == ["restored"]
