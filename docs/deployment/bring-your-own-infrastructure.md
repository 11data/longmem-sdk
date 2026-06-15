# Bring-Your-Own Infrastructure

LongMem runs two ways per tenant ([PRD-09](../roadmap/prd-09-bring-your-own-infrastructure.md)):

- **Managed (default):** your file bytes and data live on LongMem's shared infrastructure. Nothing to configure.
- **Bring-your-own (data residency):** point LongMem at **your own** object store and/or Postgres. Your data never sits on our infrastructure. This is the *data-residency* axis of privacy; it composes with [PRD-05](../roadmap/prd-05-zero-trust-architecture.md) end-to-end encryption (content secrecy).

Both are opt-in and independent — you can BYO object storage, BYO database, both, or neither. Switching is non-destructive (it does not migrate or delete existing data).

> **Server prerequisite (operators):** BYO requires `STORAGE_SECRET_KEY` to be set in the server environment (a Fernet key — generate with `python -c "from app.services.crypto import generate_key; print(generate_key())"`). It encrypts your supplied credentials at rest. If unset, the BYO endpoints return `503` and all tenants stay managed.

All requests use your `mv_…` API key: `Authorization: Bearer mv_…`.

---

## Bring-your-own object storage

Any S3-compatible bucket (AWS S3, Hetzner Object Storage, MinIO, …).

```bash
curl -X PUT https://api.longmem.dev/v1/memory/storage/config \
  -H "Authorization: Bearer mv_…" -H "Content-Type: application/json" \
  -d '{
    "backend": "s3",
    "endpoint_url": "https://s3.eu-central-1.amazonaws.com",
    "bucket": "my-longmem-bucket",
    "region": "eu-central-1",
    "access_key": "AKIA…",
    "secret_key": "…"
  }'
```

On `PUT`, LongMem runs a **write→read→delete connectivity probe** against the bucket before saving — bad credentials are rejected with a non-leaking reason and nothing is persisted. On success, new file uploads for your tenant land in **your** bucket (existing managed objects are untouched).

- `GET /v1/memory/storage/config` → current backend (never returns the secret).
- `DELETE /v1/memory/storage/config` → revert to managed storage.

**Requirements:** the credentials need read/write/delete on the bucket. Azure Blob is on the roadmap (the backend interface is Azure-ready).

---

## Bring-your-own Postgres

Route your tenant's `collections` + `memories` to your own Postgres. Authentication and billing stay on LongMem's control plane; only your *data* lives in your DB.

```bash
curl -X PUT https://api.longmem.dev/v1/memory/database/config \
  -H "Authorization: Bearer mv_…" -H "Content-Type: application/json" \
  -d '{ "backend": "postgres",
        "dsn": "postgresql://user:password@db.example.com:5432/longmem" }'
```

On `PUT`, LongMem connects, **bootstraps the schema idempotently** (creates the `longmem` schema, tables, and indexes if absent), seeds your tenant row, then stores the DSN encrypted. Your embeddings and text live in **your** pgvector — search runs there.

- `GET /v1/memory/database/config` → backend + `host:port/db` (never the password).
- `DELETE /v1/memory/database/config` → revert the data plane to the shared DB (does **not** delete your data).

**Requirements for your database:**
- Reachable from the LongMem server over the network.
- **pgvector** and **pg_trgm** extensions installed (or installable — bootstrap runs `CREATE EXTENSION IF NOT EXISTS`).
- The DSN's role must have **`CREATE` on (or ownership of) a `longmem` schema** so bootstrap can create the tables. A least-privilege role lacking this fails fast with a clear error; pre-create the schema and grant the role if you prefer tighter privileges.
- Postgres 13+ (generated columns + `hnsw` index support via pgvector).

> **Why this is the strongest privacy tier:** your memories never touch our database at all, which also means our shared-DB tenant isolation is irrelevant to you — your data is physically separate.

---

## Security notes

- Supplied credentials (S3 secret, DB DSN) are **encrypted at rest** with the server's `STORAGE_SECRET_KEY` and decrypted only in-memory to connect. They are never returned by the API or written to logs.
- `GET` config endpoints return only non-secret fields (endpoint/bucket/host).
- Connectivity is validated before anything is persisted, so a saved config is always one that worked at save time.
