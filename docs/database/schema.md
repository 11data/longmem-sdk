# Database Schema

_Captured from the live database (`longmem` schema) on 2026-06-05._

Schema name: **`longmem`** (owner `postgres`). Tables: `tenants`, `collections`, `memories`. Extension: `vector` (pgvector).

> ⚠️ The code in *this* checkout still references `memoryvault.*`. The live schema is `longmem.*` — the rename lives only in uncommitted prod edits. See [Current State](../project/current-state.md).

## `longmem.tenants`

API-key holders. Keys are stored only as SHA-256 hashes.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | `gen_random_uuid()` |
| `name` | text | tenant display name |
| `email` | text | contact |
| `api_key_hash` | text | SHA-256 of `mv_<hex>` key |
| `is_active` | bool | auth requires `true` |
| `settings` | jsonb | holds `{"tier": ..., "limits": {...}}` |
| `created_at` | timestamptz | |

## `longmem.collections`

Per-tenant namespaces for memories.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `tenant_id` | uuid FK → tenants | `ON DELETE CASCADE` |
| `name` | text | unique per tenant; auto-created on first store |
| `description` | text | |
| `metadata` | jsonb | |
| `created_at` / `updated_at` | timestamptz | |

## `longmem.memories`

Core table. One row per stored memory.

| Column | Type | Default / Notes |
|---|---|---|
| `id` | uuid PK | `gen_random_uuid()` |
| `collection_id` | uuid FK → collections | `ON DELETE CASCADE` |
| `tenant_id` | uuid FK → tenants | `ON DELETE CASCADE` |
| `text` | text | NOT NULL — **stored plaintext, sent to OpenAI** |
| `embedding` | `vector(1536)` | NOT NULL — `text-embedding-3-small` |
| `importance` | real | default `0.7` |
| `category` | text | default `'other'` |
| `source` | text | default `'api'` |
| `metadata` | jsonb | default `'{}'` |
| `text_search` | tsvector | **generated** `to_tsvector('english', text)` stored |
| `images` | jsonb | default `'[]'`; each entry `{key,url,mime,size,filename}` (migration 002) |
| `created_at` / `updated_at` | timestamptz | `now()` |

### Indexes

| Index | Type | Column |
|---|---|---|
| `memories_pkey` | btree (PK) | `id` |
| `idx_memories_embedding` | **HNSW** `vector_cosine_ops` | `embedding` |
| `idx_memories_text_search` | **GIN** | `text_search` |
| `idx_memories_tenant` | btree | `tenant_id` |
| `idx_memories_collection` | btree | `collection_id` |
| `idx_memories_category` | btree | `category` |
| `idx_memories_created` | btree | `created_at DESC` |

### Foreign keys

- `memories_collection_id_fkey` → `collections(id)` `ON DELETE CASCADE`
- `memories_tenant_id_fkey` → `tenants(id)` `ON DELETE CASCADE`

## Migrations

| File | Adds |
|---|---|
| `001_initial_schema.sql` | schema, `vector` ext, three tables, indexes, generated tsvector |
| `002_add_image_support.sql` | `memories.images JSONB NOT NULL DEFAULT '[]'` |

There is no migration-version table yet; applied state is tracked by convention only (roadmap item).

## Regenerating this doc

There is **no** autogenerator script yet. Until one exists, refresh this page from the live DB with:

```bash
ssh -i ~/.ssh/id_hetzner2 jon@100.86.115.58 \
  'cd /opt/memoryvault && set -a && . ./.env && set +a && \
   dsn=$(echo "$DATABASE_URL" | sed "s#postgresql+asyncpg://#postgresql://#") && \
   psql "$dsn" -c "\d longmem.memories" -c "\d longmem.collections" -c "\d longmem.tenants"'
```

Adding a `scripts/regenerate_schema_docs.py` (à la cc2's `regenerate.py`) is a roadmap item.
</content>
