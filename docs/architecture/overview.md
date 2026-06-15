# Architecture Overview

LongMem is a stateless FastAPI service in front of PostgreSQL+pgvector, with Redis as an embedding cache, OpenAI for embeddings, and S3 for image blobs. All persistent state lives in Postgres and S3; the app process holds none.

## Components

| Component | Role | Where |
|---|---|---|
| **nginx** | TLS termination (Cloudflare origin cert), static landing/dashboard from `/var/www/longmem`, reverse proxy `/v1/*` → app | server `:443` |
| **FastAPI app** | API, auth, quota, search orchestration, Stripe | uvicorn `127.0.0.1:8100`, 2 workers |
| **PostgreSQL + pgvector** | memories, collections, tenants; vector + FTS indexes | schema `longmem` |
| **Redis** | embedding cache (7-day TTL) to avoid redundant OpenAI calls | `redis://…/0` (code default `/1`) |
| **OpenAI** | `text-embedding-3-small` → 1536-d vectors | external |
| **Hetzner S3** | image blobs referenced from `memories.images` JSONB | region `fsn1` |
| **Stripe** | checkout, customer portal, webhooks for tier upgrades | external |

## Request flow — store a memory

```
POST /v1/memory/collections/{name}/memories
  │
  ├─ nginx proxies /v1/* → 127.0.0.1:8100
  ├─ auth: Bearer mv_… → SHA-256 → lookup longmem.tenants (active)        [auth/api_key.py]
  ├─ quota: count memories for tenant vs tier limit; 4xx if over          [billing/quota.py]
  ├─ resolve/auto-create collection (per-tenant namespace)                [routers/collections.py]
  ├─ embed text: Redis cache hit? else OpenAI → cache                     [services/embedding.py]
  └─ INSERT into longmem.memories (text, embedding, tsvector auto-gen)
```

## Request flow — search (hybrid RRF)

```
POST /v1/memory/collections/{name}/search   {query, limit, min_score, mode}
  │
  ├─ embed query (cache → OpenAI)
  ├─ vector rank:  1 - (embedding <=> query_embedding)   via HNSW cosine index
  ├─ text rank:    ts_rank_cd over generated tsvector     via GIN index
  └─ fuse: Reciprocal Rank Fusion (k=60), return top `limit` above min_score
```

`mode` selects `hybrid` (default), `vector`, or `text`. RRF merges the two rankings so a result strong in *either* signal surfaces, without score-scale calibration between them.

## Layout (deployed code, `jonameron/longmem`)

```
app/
  main.py            # app factory, router wiring, validation-error handler
  config.py          # pydantic settings (DATABASE_URL, REDIS_URL, OPENAI_*, S3_*)
  database.py        # async SQLAlchemy engine/session
  auth/api_key.py    # Bearer mv_ → tenant resolution (SHA-256 hashed keys)
  billing/
    tiers.py         # TIER_LIMITS (free/pro)
    quota.py         # check_memory_quota / check_collection_quota
  routers/
    health.py        # GET /health
    collections.py   # CRUD collections
    memories.py      # store/upload/folder/images/get/delete/search/bulk/forget
    admin.py         # tenants, me, stats
    stripe.py        # create-checkout, webhook, portal, success
  services/
    embedding.py     # OpenAI embeddings + Redis cache
    search.py        # RRF hybrid search
    storage.py       # S3 image upload / presign
migrations/
  001_initial_schema.sql
  002_add_image_support.sql
```

> ⚠️ This layout reflects the **deployed** repo. *This* checkout (`11data/memoryvault`) lacks `billing/`, `routers/stripe.py`, `services/storage.py`, and migration 002. See [Current State](../project/current-state.md).

## Key design decisions

- **Schema-namespaced tables** (`longmem.*`) keep LongMem objects isolated within a shared Postgres instance.
- **Generated `tsvector` column** (`text_search`) keeps FTS in sync with `text` automatically — no app-side maintenance.
- **HNSW over IVFFlat** for the vector index: better recall/latency at this scale without tuning `lists`.
- **Embedding cache keyed by text** lets identical/near-identical writes and repeated queries skip OpenAI.
- **Tier limits as data** (`TIER_LIMITS` dict + `tenants.settings` JSONB) rather than schema — cheap to change, but not a real subscription-state model (a roadmap item).
</content>
