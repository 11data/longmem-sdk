# API Endpoints

Base URL: `https://longmem.dev` · All routes are under `/v1/memory`.

**Auth:** every endpoint except health requires `Authorization: Bearer mv_<key>`. Invalid/missing → `401 {"detail":"Missing or invalid API key"}`.

_Captured from the deployed router definitions (`jonameron/longmem`) on 2026-06-05._

## Health

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/v1/memory/health` | no | `{"status":"ok","service":"longmem","version":"0.1.0"}` |

## Collections

| Method | Path | Description |
|---|---|---|
| GET | `/v1/memory/collections` | List collections (with `memory_count`) |
| POST | `/v1/memory/collections` | Create collection |
| GET | `/v1/memory/collections/{name}` | Get one |
| PUT | `/v1/memory/collections/{name}` | Update description/metadata |
| DELETE | `/v1/memory/collections/{name}` | Delete collection + all its memories |

Collections are also **auto-created** on first memory store. A new collection counts against the `max_collections` tier limit.

## Memories

All under `/v1/memory/collections/{name}`:

| Method | Path | Description |
|---|---|---|
| POST | `/memories` | Store one memory (`text`, `importance`, `category`, `metadata`) |
| POST | `/memories/bulk` | Bulk store (max 100) |
| POST | `/memories/upload` | Store a memory from an uploaded file (multipart; image-aware) |
| POST | `/memories/folder` | Bulk-ingest a folder upload → `FolderUploadResponse` |
| POST | `/memories/{id}/images` | Attach image(s) to an existing memory (→ S3) |
| DELETE | `/memories/{id}/images/{image_index}` | Remove one image from a memory |
| GET | `/memories/{id}` | Fetch one memory |
| DELETE | `/memories/{id}` | Delete one memory |
| POST | `/search` | Hybrid search (see below) |
| POST | `/forget` | Delete memories matching a semantic query |

Writes are subject to **quota** (`max_memories` for the tier). Over-limit →
`{"detail":"Memory limit reached (1000). Upgrade to Pro for more capacity."}`.

### Search

`POST /v1/memory/collections/{name}/search`

```json
{ "query": "what theme does the user like?", "limit": 5, "min_score": 0.3, "mode": "hybrid" }
```

- `mode`: `hybrid` (default, RRF k=60) · `vector` · `text`
- Response: `{ "results": [...], "query_embedding_ms": ..., "search_ms": ... }`
- Each result includes `text`, `category`, `score`, plus metadata.

## Admin

| Method | Path | Description |
|---|---|---|
| POST | `/v1/memory/admin/tenants` | **Create a tenant** (requires an *existing* valid key — bootstrap-only). Body: `{name, email, tier}`. Returns the new `mv_` key **once**. |
| POST | `/v1/memory/admin/rotate-key` | **Rotate the current tenant's API key** (PRD-02). Auth with the key being rotated; returns a new `mv_` key **once** and invalidates the old one immediately. Response: `{api_key, message}`. |
| GET | `/v1/memory/admin/me` | Current tenant: `{name, email, tier, limits, has_stripe, created_at}` |
| GET | `/v1/memory/admin/stats` | `{tenant, collections, memories, storage}` |

**Rotate example:**

```bash
curl -X POST https://longmem.dev/v1/memory/admin/rotate-key \
  -H "Authorization: Bearer mv_CURRENT_KEY"
# → {"api_key":"mv_NEW_KEY","message":"Key rotated. The previous key is now invalid. ..."}
# The old key now returns 401 on every endpoint.
```

> The original README documents `GET /v1/memory/stats` — that path is wrong; it's `/v1/memory/admin/stats`.

## Stripe / billing

| Method | Path | Description |
|---|---|---|
| POST | `/v1/memory/stripe/create-checkout` | Start a checkout session (upgrade to Pro) |
| POST | `/v1/memory/stripe/webhook` | Stripe webhook (tier sync on payment) |
| POST | `/v1/memory/stripe/portal` | Customer billing portal link |
| GET | `/v1/memory/stripe/success` | Post-checkout success page (HTML) |

## Error shape

FastAPI default `{"detail": ...}`. A custom handler (uncommitted prod edit) returns `422 {"detail":[...]}` for validation errors while **stripping the raw `input`** so binary payloads don't crash the API.

> Keep this page in sync: any router change ships its endpoint-doc update in the same PR (docs-driven development).
</content>
