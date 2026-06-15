# LongMem

**LongMem** is a multi-tenant **vector-memory API for AI agents**. Agents (and apps) store free-text "memories", and later retrieve the most relevant ones via hybrid semantic + keyword search. It powers persistent, long-term memory across sessions.

Live at **[longmem.dev](https://longmem.dev)**.

> ℹ️ The project was originally named **MemoryVault**; the live product is **LongMem**. The rename is still in flight across the repos — see [Current State](project/current-state.md).

## What it does

- **Store** memories with text, importance, category, metadata, and optional images.
- **Search** with Reciprocal Rank Fusion over pgvector cosine similarity (semantic) + PostgreSQL full-text (`tsvector`).
- **Organize** memories into named collections, isolated per tenant.
- **Bill** via tiers (free / pro) with quota enforcement and Stripe checkout.

## How it fits together (30-second version)

```
Agent / App
   │  Authorization: Bearer mv_…
   ▼
Cloudflare ──► nginx (longmem.dev) ──► FastAPI (127.0.0.1:8100)
                  │ static landing/dashboard       │
                  │                          ┌─────┼───────────┐
                  │                          ▼     ▼           ▼
                  │                      Postgres  Redis      OpenAI
                  │                      +pgvector (emb cache) (embeddings)
                  └─ /v1/* proxied            │
                                              ▼
                                        Hetzner S3 (images)
```

Full detail: [Architecture Overview](architecture/overview.md) · [Deployment](architecture/deployment.md).

## Where to go next

| You want to… | Read |
|---|---|
| Understand the *real* current state & known issues | [Current State](project/current-state.md) ⚠️ |
| See how the system is wired | [Architecture Overview](architecture/overview.md) |
| Know the data model | [Database Schema](database/schema.md) |
| Call the API | [API Endpoints](api/endpoints.md) |
| See what's planned & why | [Roadmap](roadmap/roadmap.md) |

## Quick API taste

```bash
# Store
curl -X POST https://longmem.dev/v1/memory/collections/my-agent/memories \
  -H "Authorization: Bearer mv_YOUR_KEY" -H "Content-Type: application/json" \
  -d '{"text":"User prefers dark mode","importance":0.8,"category":"preference"}'

# Search
curl -X POST https://longmem.dev/v1/memory/collections/my-agent/search \
  -H "Authorization: Bearer mv_YOUR_KEY" -H "Content-Type: application/json" \
  -d '{"query":"what theme does the user like?","limit":5,"mode":"hybrid"}'
```
</content>
