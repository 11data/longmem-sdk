# Deployment

_Reflects the live topology as of 2026-06-05. Single-VM deployment._

## Topology

```
Internet
  │  DNS: longmem.dev → Cloudflare (104.21.83.129 / 172.67.176.151)
  ▼
Cloudflare (proxy, hides origin)
  ▼  origin TLS via Cloudflare origin cert
nginx  (server: longmem.dev, www.longmem.dev, api.longmem.dev)
  ├─ location /      → static files in /var/www/longmem  (landing + dashboard)
  └─ location /v1/   → proxy_pass http://127.0.0.1:8100  (client_max_body_size 50M)
       ▼
FastAPI / uvicorn  (systemd: memoryvault, user jon, 2 workers, 127.0.0.1:8100)
  ├─ PostgreSQL + pgvector   (local)
  ├─ Redis                   (local)
  ├─ OpenAI                  (external)
  └─ Hetzner S3 fsn1         (external, images)
```

## Host

| | |
|---|---|
| Provider | Hetzner Cloud, CX-class, 4 GB RAM, Nuremberg `nbg1` |
| Hostname | `ubuntu-4gb-nbg1-1` |
| Public IP | `91.99.24.211`-class is **firewalled on :22**; SSH is **Tailscale-only** |
| Tailscale | node `longmem-dev` → `100.86.115.58` |
| SSH | `ssh -i ~/.ssh/id_hetzner2 jon@100.86.115.58` |

> Note: the Tailscale node *labelled* `11data-prod` (`100.66.93.93`) is a **different** box (hostname `11data-test`, serves `projects.11data.ai`) and does **not** run LongMem. Don't confuse them.

## Service

```ini
# systemd unit: memoryvault   (as actually running — NOT what repo deploy/ says)
[Service]
User=jon
WorkingDirectory=/opt/memoryvault
EnvironmentFile=/opt/memoryvault/.env
ExecStart=/opt/memoryvault/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8100 --workers 2
Restart=on-failure
```

Common operations (read the [Current State](../project/current-state.md) warning about uncommitted edits **before** any git operation on the box):

```bash
ssh -i ~/.ssh/id_hetzner2 jon@100.86.115.58
systemctl status memoryvault
sudo systemctl restart memoryvault          # after pulling new code
journalctl -u memoryvault -f                 # logs
curl -s http://127.0.0.1:8100/v1/memory/health
```

## Configuration (`/opt/memoryvault/.env`)

| Var | Purpose |
|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://longmem:…@localhost:5432/longmem` |
| `REDIS_URL` | embedding cache |
| `OPENAI_API_KEY` | embeddings |
| `S3_ENDPOINT_URL` / `S3_ACCESS_KEY` / `S3_SECRET_KEY` / `S3_BUCKET` / `S3_REGION` | Hetzner object storage for images (`fsn1`) |
| `HOST` / `PORT` | bind (`0.0.0.0` / `8100`) |
| `STRIPE_*` | Stripe keys / webhook secret (in deployed env) |

## Migrations

Raw SQL, applied manually:

```bash
psql "$DATABASE_URL_plain" -f migrations/001_initial_schema.sql
psql "$DATABASE_URL_plain" -f migrations/002_add_image_support.sql
```

There is **no migration runner / version table** yet — applied state is tracked only by convention. Adding a real migration tool (e.g. Alembic or a `schema_migrations` table) is a roadmap item.

## Known deployment debt

- **No CI/CD** — changes have been edited directly on the box (cause of the uncommitted drift).
- **Repo `deploy/memoryvault.service` is wrong** (`/home/clawd`, `User=clawd`); reality is `/opt/memoryvault`, `User=jon`. Fix as part of [PRD-01](../roadmap/prd-01-source-of-truth-reconciliation.md).
- **Single VM, no documented backups** for Postgres or S3.
- App runs as a **personal user (`jon`)**, not a dedicated service account.
</content>
