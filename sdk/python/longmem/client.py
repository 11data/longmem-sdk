"""LongMem Python SDK — a tiny, zero-dependency client for the LongMem memory API.

    from longmem import Longmem

    mem = Longmem()                       # reads LONGMEM_API_KEY from the environment
    mem.add("Alex prefers dark mode", collection="prefs")
    hits = mem.search("what theme does Alex like?")
    for h in hits:
        print(h["score"], h["text"])

Mirrors the ergonomics of comparable memory APIs (`add` / `search`) while staying
faithful to LongMem's collection model. Uses only the Python standard library, so
installing it pulls in nothing else.
"""

import json
import os
import time
import urllib.error
import urllib.request

__all__ = ["Longmem", "LongmemError", "LongmemAPIError"]

DEFAULT_BASE_URL = "https://longmem.dev"

# Transient HTTP statuses worth retrying (rate-limit + transient server/proxy errors).
_RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})

# Server caps a bulk request at 100 memories; add_many() chunks to this.
_BULK_CAP = 100

# Indirected so tests can monkeypatch it to a no-op (no real waiting in unit tests).
_sleep = time.sleep


def _parse_retry_after(value: str | None) -> float | None:
    """Parse a Retry-After header value to seconds. Supports the integer-seconds form;
    HTTP-date form is ignored (we fall back to exponential backoff)."""
    if not value:
        return None
    try:
        secs = float(value.strip())
        return secs if secs >= 0 else None
    except ValueError:
        return None


class LongmemError(Exception):
    """Base class for SDK errors (config/usage)."""


class LongmemAPIError(LongmemError):
    """The API returned a non-2xx response."""

    def __init__(self, status: int, message: str, body: str = ""):
        self.status = status
        self.body = body
        super().__init__(f"LongMem API error {status}: {message}")


def _http(url: str, method: str, headers: dict, payload: bytes | None, timeout: float):
    """Perform one HTTP request via the stdlib. Isolated so tests can monkeypatch it.

    Returns (status_code, body_text, retry_after_seconds). Network/HTTP errors are
    normalised so callers only deal with that tuple; ``retry_after_seconds`` is parsed
    from the Retry-After header when present, else None."""
    req = urllib.request.Request(url, data=payload, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8"), None
    except urllib.error.HTTPError as e:  # 4xx/5xx still carry a body
        retry_after = _parse_retry_after(e.headers.get("Retry-After") if e.headers else None)
        return e.code, e.read().decode("utf-8", "replace"), retry_after
    except urllib.error.URLError as e:  # DNS/connection/timeout
        raise LongmemError(f"Could not reach LongMem at {url}: {e.reason}") from e


class Longmem:
    """Client for the LongMem memory API.

    Args:
        api_key: your `mv_...` key. Defaults to the ``LONGMEM_API_KEY`` env var.
        base_url: API origin. Defaults to ``LONGMEM_BASE_URL`` or https://longmem.dev.
        timeout: per-request timeout in seconds.
        max_retries: how many times to retry a transient failure (429/5xx/network) with
            exponential backoff. 0 disables retries. Defaults to 2 (up to 3 attempts).
        backoff_base: initial backoff in seconds (doubles each retry, capped at
            ``backoff_cap``). A server ``Retry-After`` header takes precedence.
    """

    def __init__(self, api_key: str | None = None, base_url: str | None = None,
                 timeout: float = 30.0, max_retries: int = 2,
                 backoff_base: float = 0.5, backoff_cap: float = 8.0):
        self.api_key = api_key or os.environ.get("LONGMEM_API_KEY")
        if not self.api_key:
            raise LongmemError(
                "No API key. Pass api_key=... or set the LONGMEM_API_KEY environment variable."
            )
        self.base_url = (base_url or os.environ.get("LONGMEM_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.timeout = timeout
        self.max_retries = max(0, int(max_retries))
        self.backoff_base = backoff_base
        self.backoff_cap = backoff_cap

    # ── transport ────────────────────────────────────────────────────────────
    def _backoff(self, attempt: int, retry_after: float | None) -> float:
        """Seconds to wait before retry ``attempt`` (0-based). A server Retry-After wins;
        otherwise exponential backoff capped at ``backoff_cap``."""
        if retry_after is not None:
            return min(retry_after, self.backoff_cap)
        return min(self.backoff_base * (2 ** attempt), self.backoff_cap)

    def _request(self, method: str, path: str, body: dict | list | None = None) -> dict | list:
        url = f"{self.base_url}{path}"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
        }
        payload = None
        if body is not None:
            payload = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"

        # Retry transient failures (network errors + 429/5xx) with exponential backoff.
        attempt = 0
        while True:
            try:
                status, text, retry_after = _http(url, method, headers, payload, self.timeout)
            except LongmemError:
                if attempt >= self.max_retries:
                    raise
                _sleep(self._backoff(attempt, None))
                attempt += 1
                continue
            if status in _RETRY_STATUSES and attempt < self.max_retries:
                _sleep(self._backoff(attempt, retry_after))
                attempt += 1
                continue
            break

        if status == 204 or not text:
            return {}
        try:
            data = json.loads(text)
        except ValueError:
            data = {"raw": text}
        if not (200 <= status < 300):
            msg = data.get("detail") if isinstance(data, dict) else text
            raise LongmemAPIError(status, str(msg or "request failed"), text)
        return data

    # ── memories ─────────────────────────────────────────────────────────────
    def add(
        self,
        text: str,
        *,
        collection: str = "default",
        importance: float = 0.7,
        category: str = "other",
        metadata: dict | None = None,
        source: str = "sdk",
        container_tag: str | None = None,
    ) -> dict:
        """Store a memory verbatim in ``collection`` and return the created record.

        ``container_tag`` is an optional sub-namespace within the collection (e.g. an
        end-user id) you can later filter searches by."""
        body = {
            "text": text,
            "importance": importance,
            "category": category,
            "source": source,
            "metadata": metadata or {},
        }
        if container_tag is not None:
            body["container_tag"] = container_tag
        return self._request("POST", f"/v1/memory/collections/{collection}/memories", body)

    def add_many(
        self,
        items: list,
        *,
        collection: str = "default",
        container_tag: str | None = None,
        importance: float = 0.7,
        category: str = "other",
        source: str = "sdk",
    ) -> dict:
        """Bulk-store many memories in one or more batched calls — far faster than looping
        ``add()`` for imports. ``items`` is a list of plain strings or dicts; a dict may set
        any per-item field (``text`` required, plus optional ``importance``, ``category``,
        ``source``, ``metadata``, ``container_tag``) and falls back to the call-level
        defaults. Posts to the bulk endpoint in chunks of <=100 (so retries apply per chunk)
        and returns ``{"created": <int>, "ids": [...]}`` aggregated across chunks."""
        memories = []
        for it in items:
            mem = {"text": it} if isinstance(it, str) else dict(it)
            if "text" not in mem:
                raise LongmemError("each item must be a string or a dict with a 'text' field")
            mem.setdefault("importance", importance)
            mem.setdefault("category", category)
            mem.setdefault("source", source)
            mem.setdefault("metadata", {})
            if container_tag is not None:
                mem.setdefault("container_tag", container_tag)
            memories.append(mem)

        created, ids = 0, []
        for i in range(0, len(memories), _BULK_CAP):
            chunk = memories[i:i + _BULK_CAP]
            resp = self._request(
                "POST", f"/v1/memory/collections/{collection}/memories/bulk", chunk)
            if isinstance(resp, dict):
                created += int(resp.get("created", len(chunk)))
                ids.extend(resp.get("ids", []))
        return {"created": created, "ids": ids}

    def remember(self, content: str, *, collection: str = "default", sync: bool = True) -> dict:
        """Extract typed atomic facts from ``content`` (graph memory) and store them,
        linking updates/extends to existing memories.

        With ``sync=True`` (default) extraction runs inline and the facts are returned.
        With ``sync=False`` it is queued for the background worker and a ``job_id`` is
        returned immediately (poll ``/extract/job/{id}``)."""
        path = f"/v1/memory/collections/{collection}/remember" + ("?sync=true" if sync else "")
        return self._request("POST", path, {"content": content})

    def update(self, memory_id: str, *, collection: str = "default", text: str | None = None,
               importance: float | None = None, category: str | None = None,
               metadata: dict | None = None) -> dict:
        """Partially update a memory — only the provided fields change. Updating
        ``text`` re-embeds it server-side so search stays consistent."""
        body = {k: v for k, v in {"text": text, "importance": importance,
                                  "category": category, "metadata": metadata}.items()
                if v is not None}
        if not body:
            raise LongmemError("update() needs at least one field to change.")
        return self._request("PATCH", f"/v1/memory/collections/{collection}/memories/{memory_id}", body)

    def search(
        self,
        query: str,
        *,
        collection: str | None = None,
        limit: int = 5,
        min_score: float = 0.3,
        mode: str = "hybrid",
        category: str | None = None,
        container_tag: str | None = None,
    ) -> list[dict]:
        """Search memories. Without ``collection`` it searches across all of them.
        ``container_tag`` scopes the search to a sub-namespace.
        Returns the list of result records (highest score first)."""
        body: dict = {"query": query, "limit": limit, "min_score": min_score, "mode": mode}
        if category is not None:
            body["category"] = category
        if container_tag is not None:
            body["container_tag"] = container_tag
        path = "/v1/memory/search" if collection is None else f"/v1/memory/collections/{collection}/search"
        resp = self._request("POST", path, body)
        return resp.get("results", []) if isinstance(resp, dict) else resp

    def get(self, memory_id: str, *, collection: str = "default") -> dict:
        """Fetch one memory by id."""
        return self._request(
            "GET", f"/v1/memory/collections/{collection}/memories/{memory_id}")

    def list_memories(self, *, collection: str = "default", limit: int = 50, offset: int = 0,
                      include_archived: bool = False) -> list[dict]:
        """List a collection's memories, newest first (pinned first). Soft-archived memories
        are hidden unless ``include_archived=True``. Returns the list of memories."""
        path = (f"/v1/memory/collections/{collection}/memories"
                f"?limit={int(limit)}&offset={int(offset)}"
                f"&include_archived={'true' if include_archived else 'false'}")
        resp = self._request("GET", path)
        return resp if isinstance(resp, list) else []

    def move(self, memory_id: str, *, collection: str = "default", to_collection: str) -> dict:
        """Move a memory to another collection (the target is created if needed). Returns
        ``{moved: bool, ...}``."""
        return self._request(
            "POST", f"/v1/memory/collections/{collection}/memories/{memory_id}/move",
            body={"to_collection": to_collection})

    def delete(self, memory_id: str, *, collection: str = "default") -> dict:
        """Delete one memory by id (also removes its stored files). Returns ``{}``."""
        return self._request(
            "DELETE", f"/v1/memory/collections/{collection}/memories/{memory_id}")

    def forget(self, query: str, *, collection: str = "default",
               min_score: float = 0.5, limit: int = 10) -> dict:
        """Delete the memories that semantically match ``query`` above ``min_score`` —
        "forget what I said about X" without needing ids. Returns ``{"deleted": <int>}``.
        Destructive: start with a high ``min_score``."""
        return self._request("POST", f"/v1/memory/collections/{collection}/forget",
                             {"query": query, "min_score": min_score, "limit": limit})

    # ── collections ──────────────────────────────────────────────────────────
    def collections(self) -> list[dict]:
        """List the collections this key can see."""
        resp = self._request("GET", "/v1/memory/collections")
        return resp if isinstance(resp, list) else resp.get("collections", [])

    def delete_collection(self, collection: str) -> dict:
        """Delete a whole collection and every memory in it (also their files). Returns
        ``{}``. Destructive and irreversible."""
        return self._request("DELETE", f"/v1/memory/collections/{collection}")

    def profile(self, collection: str) -> dict:
        """Get the LLM-built profile summary for ``collection`` (graph memory)."""
        return self._request("GET", f"/v1/memory/collections/{collection}/profile")

    # ── intelligent memory ─────────────────────────────────────────────────────
    def related(self, memory_id: str, *, collection: str = "default",
                limit: int = 5, min_score: float = 0.0) -> list[dict]:
        """Memories semantically related to ``memory_id`` — its nearest neighbours by
        embedding, excluding itself, archived, and superseded rows. Returns the result list."""
        path = (f"/v1/memory/collections/{collection}/memories/{memory_id}/related"
                f"?limit={int(limit)}&min_score={float(min_score)}")
        resp = self._request("GET", path)
        return resp.get("results", []) if isinstance(resp, dict) else resp

    def dedup(self, *, collection: str = "default", threshold: float = 0.95,
              dry_run: bool = True) -> dict:
        """Find near-identical memories (cosine >= ``threshold``) and, unless ``dry_run``,
        consolidate each cluster to one keeper. Returns ``{clusters, duplicate_count,
        deleted, dry_run}``. Pinned memories are always kept."""
        return self._request("POST", f"/v1/memory/collections/{collection}/dedup",
                             {"threshold": threshold, "dry_run": dry_run})

    def contradictions(self, *, collection: str = "default", limit: int = 100) -> list[dict]:
        """Where the current truth changed: each ``{current, superseded}`` pair from graph
        supersession, newest first."""
        resp = self._request("GET", f"/v1/memory/collections/{collection}/contradictions?limit={int(limit)}")
        return resp.get("contradictions", []) if isinstance(resp, dict) else resp

    def pin(self, memory_id: str, *, collection: str = "default", pinned: bool = True) -> dict:
        """Pin (or unpin) a memory — pinned memories are always kept by dedup and rank
        higher in listings. Returns the updated memory."""
        return self._request(
            "POST", f"/v1/memory/collections/{collection}/memories/{memory_id}/pin",
            {"pinned": pinned})

    def archive(self, memory_id: str, *, collection: str = "default", archived: bool = True) -> dict:
        """Archive (or restore) a memory — archived memories drop out of default search and
        listing but stay restorable. Returns the updated memory."""
        return self._request(
            "POST", f"/v1/memory/collections/{collection}/memories/{memory_id}/archive",
            {"archived": archived})

    def health(self, *, collection: str = "default", stale_days: int = 90) -> dict:
        """Memory-health summary for a collection: ``{total, current, archived, pinned, stale,
        expired, supersessions, categories, needs_attention}`` — cheap COUNT aggregates for
        spotting drift in a shared collection. Returns ``{"exists": False}`` if unknown."""
        return self._request("GET", f"/v1/memory/collections/{collection}/health?stale_days={int(stale_days)}")

    def summary(self, *, collection: str = "default", limit: int = 50) -> dict:
        """Board-report briefing of a collection: ``{summary, themes, based_on, generated_at}`` —
        one bounded, cached LLM call over the top ``limit`` memories (by importance + recency).
        The Reporting-agent view: one agent's writes become another's briefing."""
        return self._request("GET", f"/v1/memory/collections/{collection}/summary?limit={int(limit)}")

    def archive_stale(self, *, collection: str = "default", older_than_days: int = 90,
                      dry_run: bool = True) -> dict:
        """Bulk-archive memories not updated in ``older_than_days`` days (skipping pinned).
        ``dry_run`` (default) returns ``{would_archive}`` without changing anything; set it
        False to archive and get ``{archived}``."""
        return self._request("POST", f"/v1/memory/collections/{collection}/archive-stale",
                             {"older_than_days": older_than_days, "dry_run": dry_run})

    # ── managed connectors ─────────────────────────────────────────────────────
    def create_connection(self, provider: str, *, name: str | None = None,
                          collection: str = "default", container_tag: str | None = None,
                          config: dict | None = None, credentials: dict | None = None) -> dict:
        """Create a managed connection that LongMem syncs server-side (e.g. Slack, Notion,
        Google Drive, Linear, Confluence, Gmail, HubSpot). ``credentials`` (e.g.
        ``{"token": ...}``) are encrypted at rest and never returned. Returns the connection."""
        body: dict = {"provider": provider, "collection": collection,
                      "config": config or {}, "credentials": credentials or {}}
        if name is not None:
            body["name"] = name
        if container_tag is not None:
            body["container_tag"] = container_tag
        return self._request("POST", "/v1/memory/connections", body)

    def list_connections(self) -> list[dict]:
        """List this tenant's connections (no credentials)."""
        resp = self._request("GET", "/v1/memory/connections")
        return resp if isinstance(resp, list) else resp.get("connections", [])

    def get_connection(self, connection_id: str) -> dict:
        """Fetch one connection by id (no credentials)."""
        return self._request("GET", f"/v1/memory/connections/{connection_id}")

    def delete_connection(self, connection_id: str) -> dict:
        """Remove a connection. Memories it already synced are kept. Returns ``{}``."""
        return self._request("DELETE", f"/v1/memory/connections/{connection_id}")

    def sync_connection(self, connection_id: str) -> dict:
        """Trigger a server-side sync now. Returns ``{synced, cursor, status}`` on success
        or ``{status: "error", error}`` on failure (the run is also recorded)."""
        return self._request("POST", f"/v1/memory/connections/{connection_id}/sync")

    def connection_runs(self, connection_id: str, *, limit: int = 20) -> list[dict]:
        """Recent sync runs for a connection (newest first): each
        ``{id, status, synced_count, error, created_at}``."""
        resp = self._request("GET", f"/v1/memory/connections/{connection_id}/runs?limit={int(limit)}")
        return resp if isinstance(resp, list) else resp.get("runs", [])

    # --- operator / admin (require an admin-flagged API key) ---

    def connector_health(self, *, hours: int = 24) -> list[dict]:
        """Admin: cross-tenant connector-sync health over the last ``hours`` — a list of
        ``{provider, runs, errors, last_run}``. Requires an admin-flagged key (else 403)."""
        resp = self._request("GET", f"/v1/memory/admin/connectors?hours={int(hours)}")
        return resp if isinstance(resp, list) else []

    def connector_status(self) -> list[dict]:
        """Admin: cross-tenant connection counts by status — a list of ``{status, n}`` for
        ``active``/``error``/``paused`` so auto-paused connectors surface. Requires an
        admin-flagged key (else 403)."""
        resp = self._request("GET", "/v1/memory/admin/connectors/status")
        return resp if isinstance(resp, list) else []

    def admin_memory_health(self) -> dict:
        """Admin: fleet-wide memory hygiene across all collections — ``{total, current, archived,
        stale, expired, supersessions, needs_attention}``. The cross-tenant companion to
        :meth:`health`. Requires an admin-flagged key (else 403)."""
        return self._request("GET", "/v1/memory/admin/memory-health")

    # --- portability: own your knowledge, move it off any vendor ---

    def export_account(self) -> dict:
        """Export this tenant's full knowledge base as a JSON dump — ``{tenant, collections,
        memories, exported_at, truncated}``. Text-only (no vendor-specific vectors), so it can
        be re-imported anywhere. The durability pillar: knowledge survives vendor changes."""
        return self._request("GET", "/v1/memory/admin/export")

    def import_memories(self, memories: list[dict], *, collections: list[dict] | None = None,
                        into_collection: str | None = None) -> dict:
        """Re-ingest an :meth:`export_account` dump (or any list of ``{text, collection?, …}``)
        into this tenant. Text is re-embedded with the active model, collections are created as
        needed, ids are reassigned. Pass ``into_collection`` to collapse everything into one.
        Returns ``{imported, skipped, collections}``."""
        body: dict = {"memories": memories}
        if collections is not None:
            body["collections"] = collections
        if into_collection is not None:
            body["into_collection"] = into_collection
        return self._request("POST", "/v1/memory/admin/import", body=body)
