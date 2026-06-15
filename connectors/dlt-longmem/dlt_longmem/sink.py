"""Pure (dlt-free) core of the LongMem dlt destination.

Kept import-free of `dlt` so it's unit-testable without installing dlt. The `@dlt.destination`
wrapper in `__init__` is a thin shim over these functions.
"""

import json

DEFAULT_BASE_URL = "https://longmem.dev"
MAX_TEXT = 10000  # LongMem MemoryCreate.text cap
BULK_CAP = 100    # LongMem /memories/bulk cap
# Columns we'll treat as the memory body if `text_field` isn't given, in priority order.
TEXT_CANDIDATES = ("content", "text", "body", "summary", "description", "title")


def _jsonable(d: dict) -> dict:
    """Coerce values to JSON-serialisable, stringifying anything exotic (datetimes…)."""
    out = {}
    for k, v in d.items():
        try:
            json.dumps(v)
            out[k] = v
        except (TypeError, ValueError):
            out[k] = str(v)
    return out


def record_to_memory(row: dict, text_field: str | None = None, container_tag: str | None = None) -> dict:
    """Map one dlt record (a dict) to a LongMem MemoryCreate payload.

    The text comes from `text_field` if given, else the first present TEXT_CANDIDATES
    column, else the whole row as JSON. Remaining columns are kept as `metadata` so the
    structured data is still queryable/filterable. Long text is truncated to LongMem's
    cap (chunking large documents is the drop-based path's job)."""
    used = None
    if text_field and row.get(text_field) is not None:
        used = text_field
    else:
        used = next((c for c in TEXT_CANDIDATES if row.get(c)), None)
    txt = str(row[used]) if used else json.dumps(row, default=str, ensure_ascii=False)

    meta = _jsonable({k: v for k, v in row.items() if k != used})
    mem = {"text": txt[:MAX_TEXT], "category": "dlt", "source": "dlt", "metadata": meta}
    if container_tag:
        mem["container_tag"] = container_tag
    return mem


def post_memories(http, base_url: str, api_key: str, collection: str, memories: list[dict]) -> int:
    """POST memories to LongMem's bulk endpoint in <=BULK_CAP chunks. Returns count created.
    `http` is any object with a `.post(url, headers=, json=, timeout=)` returning a response
    with `.raise_for_status()` and `.json()` (httpx.Client or a test double)."""
    if not memories:
        return 0
    url = f"{base_url.rstrip('/')}/v1/memory/collections/{collection}/memories/bulk"
    created = 0
    for i in range(0, len(memories), BULK_CAP):
        chunk = memories[i:i + BULK_CAP]
        r = http.post(url, headers={"Authorization": f"Bearer {api_key}"}, json=chunk, timeout=120)
        r.raise_for_status()
        try:
            created += int(r.json().get("created", len(chunk)))
        except Exception:  # noqa: BLE001 — count is best-effort
            created += len(chunk)
    return created
