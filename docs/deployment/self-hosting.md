# Self-Hosting LongMem

Run the whole LongMem stack (API + Postgres/pgvector + Redis) on your own box. This
is the *run-it-yourself* path; if you instead want to use the managed service but keep
your data on your own infra, see [Bring-Your-Own Infrastructure](bring-your-own-infrastructure.md).

> **License:** self-hosted is unlimited and free (see [PRD-07 pricing](../roadmap/prd-07-competitive-pricing.md)).

## Prerequisites
- Docker + Docker Compose.
- An OpenAI API key (for embeddings) — *or* plan to add a local-embeddings option later (roadmap 1.3).

## Quick start (Docker Compose)
The repo ships a [`docker-compose.yml`](../../docker-compose.yml) with three services: `db`
(`pgvector/pgvector:pg16`), `redis`, and `api` (built from the `Dockerfile`).

```bash
cp .env.example .env          # then edit — see "Configuration" below
export POSTGRES_PASSWORD=change-me
export OPENAI_API_KEY=sk-...
docker compose up -d --build
curl -s http://127.0.0.1:8100/v1/memory/health   # {"status":"ok",...}
```

The `db` service auto-applies `migrations/001_initial_schema.sql` on first boot (mounted
into `docker-entrypoint-initdb.d`). **Apply the remaining migrations** with the runner
(see below) — the init mount only covers `001`.

## Configuration
Copy `.env.example` → `.env`. Minimum to run:

| Var | Purpose |
|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://longmem:<pw>@db:5432/longmem` |
| `REDIS_URL` | `redis://redis:6379/0` |
| `OPENAI_API_KEY` | embeddings |

Optional, by feature:
- **Image uploads:** `S3_ENDPOINT_URL`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET`, `S3_REGION` (any S3-compatible store).
- **Bring-your-own storage/DB** (per-tenant): `STORAGE_SECRET_KEY` — a Fernet key (`python -c "from app.services.crypto import generate_key; print(generate_key())"`). Empty = disabled.
- **Secret-detection policy:** `SECRET_SCAN_MODE` = `warn` (default) or `block`.
- **Billing:** `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, the `STRIPE_PRICE_*` IDs. Omit to run without billing.
- **Email:** `RESEND_API_KEY`, `RESEND_FROM_EMAIL`.

## Migrations
Migrations are versioned in `migrations/NNN_*.sql` and tracked in a `schema_migrations`
ledger ([PRD-11](../roadmap/prd-11-migration-runner.md)). Run as a **DDL-capable role**
(not the app's runtime role):

```bash
# inside the api container (or any host with the repo + asyncpg):
python -m app.migrate status                       # what's applied / pending
python -m app.migrate apply                         # apply pending, in order
# adopting on a DB already at head (e.g. compose initdb applied 001):
python -m app.migrate baseline --versions 1
```

pgvector + pg_trgm must be available (the `pgvector/pgvector` image has them; the runner's
schema bootstrap does `CREATE EXTENSION IF NOT EXISTS`).

## First tenant / API key
Use `scripts/create_tenant.py` (or the admin endpoint from an existing tenant) to mint a
tenant + `mv_…` key, then:

```bash
curl -X POST http://127.0.0.1:8100/v1/memory/collections/my-agent/memories \
  -H "Authorization: Bearer mv_..." -H "Content-Type: application/json" \
  -d '{"text":"User prefers dark mode","importance":0.8}'
```

## Operations
- **Backups:** `scripts/backup_db.sh` (pg_dump → S3) + `scripts/restore_drill.sh` to verify restores ([PRD-12](../roadmap/prd-12-backups-restore-drill.md)).
- **Health:** `GET /v1/memory/health`.
- **Tenant isolation:** the shared DB enforces per-tenant RLS ([PRD-10](../roadmap/prd-10-tenant-isolation-hardening.md)) — keep the app's DB role **non-superuser** (superusers bypass RLS).

## Updating
Pull, rebuild, apply any new migrations:
```bash
git pull && docker compose up -d --build && python -m app.migrate apply
```
