# Onboarding & Signup Flow

_How a tenant (account + API key) comes into existence. Captured from deployed `app/routers/stripe.py` + `admin.py` on 2026-06-05._

There are **two** paths. The public one is Stripe-based; the admin one is bootstrap-only.

## 1. Public self-serve (the real signup) — via Stripe Checkout

```
Landing page (/#pricing)
  │  POST /v1/memory/stripe/create-checkout  {tier: "free"|"pro"}
  ▼
create_checkout → Stripe Checkout Session (mode: subscription)
  │   • free tier → stripe_free_price_id ($0), payment_method_collection="if_required"  → NO card needed
  │   • pro  tier → stripe_pro_price_id
  ▼  user completes checkout on Stripe
Stripe → POST /v1/memory/stripe/webhook   event: checkout.session.completed
  │   • idempotency: skip if a tenant already has this settings->>'stripe_customer_id'   ⚠️ (misses repeat signups — PRD-03 P1)
  │   • INSERT tenant: name = email.split("@")[0], settings = {tier, stripe_customer_id, stripe_subscription_id, limits}
  │   • generate mv_ key; cache plaintext in Redis  mv:checkout:{session_id}  (TTL 30 min)
  ▼
GET /v1/memory/stripe/success?session_id=…  → reads key from Redis → reveals it ONCE (HTML)
```

**Subscription lifecycle (webhook):**
- `customer.subscription.updated` → re-derive tier from price id; update `settings.tier` + `limits`.
- `customer.subscription.deleted` → set `is_active = false` (tenant can no longer authenticate).

**Billing portal:** `POST /v1/memory/stripe/portal` (auth'd) → Stripe billing portal link (uses `settings.stripe_customer_id`).

### Known issues (tracked in [PRD-03](../roadmap/prd-03-onboarding-and-accounts.md))
- **Duplicate tenants** when the same person checks out twice (idempotency keyed only on `stripe_customer_id`).
- **No signup visibility** — only a `logger.info`; no alert/metric.
- **Key delivery is fragile** — one-time reveal, 30-min Redis TTL, no email; lost = gone (until [PRD-02](../roadmap/prd-02-api-key-rotation.md) rotation, now available).
- **~0% activation** — most signups never store a memory.
- **All signup blocked if Stripe is down** (even free).

## 2. Admin / bootstrap (not public)

```
POST /v1/memory/admin/tenants   (requires an EXISTING valid mv_ key)   → returns new key once
scripts/create_tenant.py        (runs against the DB directly)         → mints the first/any key
```

Used to seed the first tenant and for support/internal accounts. This is the path the original README/docs described — it is **not** how external users sign up.

## Identity model (current)

- A "tenant" = one row in `longmem.tenants` with one `api_key_hash`. The API key **is** the identity; there's no login, password, or email verification.
- `name` is derived from the email local-part and is **not unique**.
- Tier + Stripe linkage live in `settings` JSONB.

Hardening this (unique identity, email verification, multi-key) is future work — see PRD-03 and the PRD-02 follow-up.
</content>
