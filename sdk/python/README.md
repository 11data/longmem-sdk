# longmem — Python SDK

Zero-dependency Python client for [LongMem](https://longmem.dev), the privacy-first
long-term memory API for AI agents.

```python
from longmem import Longmem

mem = Longmem()                       # reads LONGMEM_API_KEY from the environment
mem.add("Alex prefers dark mode", collection="prefs")
for hit in mem.search("what theme does Alex like?"):
    print(round(hit["score"], 3), hit["text"])
```

## Install

```
pip install longmem      # publishing to PyPI is pending; until then install from source:
pip install "git+https://github.com/11data/longmem-sdk#subdirectory=sdk/python"
```

> `pip install longmem` is **coming soon** — the package is built and tested but not
> yet published to PyPI.

## Usage

```python
from longmem import Longmem

mem = Longmem(api_key="mv_...")           # or set LONGMEM_API_KEY
# point at dev/self-hosted with base_url= or LONGMEM_BASE_URL

mem.add("text", collection="notes", importance=0.8, category="note", metadata={"k": "v"})
mem.add_many(["one", {"text": "two", "container_tag": "user-1"}], collection="notes")  # bulk, chunked to 100/call
mem.search("query")                        # across all collections
mem.search("query", collection="notes")    # scoped, mode="hybrid|vector|text"
mem.update(memory_id, collection="notes", text="corrected")   # partial update, re-embeds
mem.get(memory_id, collection="notes")                         # fetch one
mem.delete(memory_id, collection="notes")                      # delete one
mem.forget("anything about project Icarus", collection="notes")  # semantic delete (destructive)
mem.delete_collection("scratch")                               # drop a whole collection
mem.remember("Alex moved from Google to Stripe", collection="people")  # graph extract
mem.profile("people")                      # LLM summary of a collection
mem.collections()                          # list collections
```

### Intelligent memory & operations

```python
mem.list_memories(collection="notes", limit=50)          # page a collection, newest first
mem.move(memory_id, collection="notes", to_collection="archive")  # move between collections
mem.related(memory_id, collection="notes")               # nearest neighbours
mem.contradictions(collection="people")                  # where the current truth changed
mem.summary(collection="people")                         # board-report briefing: summary + themes
mem.health(collection="people")                          # stale/expired/supersessions + needs_attention
mem.dedup(collection="notes", dry_run=True)              # find/collapse near-duplicates
mem.archive_stale(collection="notes", older_than_days=90, dry_run=True)  # retire stale (reversible)

# portability — your knowledge isn't locked to any vendor
dump = mem.export_account()                               # full knowledge base (text, re-embeddable)
mem.import_memories(dump["memories"], into_collection="restored")

# operator (admin-flagged key)
mem.admin_memory_health()                                # fleet-wide hygiene across all collections
```

Errors raise `LongmemAPIError` (with `.status`) for non-2xx responses, or
`LongmemError` for config/network problems.

### Automatic retries

Transient failures — network errors and `429`/`500`/`502`/`503`/`504` responses — are
retried automatically with exponential backoff, honoring a `Retry-After` header when the
server sends one. `4xx` responses (e.g. a bad key) are returned immediately, never retried.

```python
mem = Longmem(max_retries=2,        # up to 3 attempts total; 0 disables retries
              backoff_base=0.5,     # seconds; doubles each retry
              backoff_cap=8.0)
```

## Why LongMem

- Hybrid search (vector + keyword) out of the box.
- Graph memory: automatic fact extraction, updates/supersedes, forgetting.
- Privacy-first: self-hostable, on-box embeddings, strict tenant isolation.
- Zero runtime dependencies — this client uses only the standard library.

MIT licensed. Source: https://github.com/11data/longmem-sdk
