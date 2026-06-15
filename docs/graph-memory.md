# Graph memory

What turns LongMem from a **vector store** (dump text, search by similarity) into a
**memory system** that understands how facts relate and change over time.

## The core idea

A plain vector store treats every dropped sentence as independent. Tell it "Alex works
at Google" today and "Alex moved to Stripe" next month, and a search for "where does
Alex work?" returns **both** — contradictions included. Graph memory extracts discrete
facts, links them, and knows the new one **supersedes** the old.

## The pipeline (`/remember`)

**1. Extraction** (`extract_facts`, an LLM call) — messy input → atomic, typed facts.
"Had a call with Alex, now a PM at Stripe; he likes mornings" becomes:

- `"Alex works at Stripe as a PM"` — type **fact**
- `"Alex prefers morning meetings"` — type **preference**

Three types: **fact** (stable), **preference** (likes/habits), **episode** (one-off
events). The model can attach an `expires_at` to time-bound facts ("meeting at 3pm
today" → expires tomorrow).

**2. Storage** (`store_facts`) — each fact becomes its own embedded (searchable) memory,
tagged with its `memory_type` and `source='extracted'`.

**3. Relating** (`relate`) — the graph part. For each new fact, find the most **similar
existing** memory (cosine similarity > 0.55), then ask the LLM *how NEW relates to OLD*:

- **`updates`** — NEW contradicts/replaces OLD (the situation changed). → the old
  memory's `is_latest` flag flips to **false**, and an edge is written.
- **`extends`** — NEW adds detail without contradicting. → both stay current, linked.
- **`none`** — unrelated. → no edge.

Links live in a `memory_edges` table (`src_id → dst_id`, `relation`).

## How it shows up in search

Every search filters on:

```sql
is_latest IS NOT FALSE AND (expires_at IS NULL OR expires_at > now())
```

So by default you get **current truth only** — superseded facts ("Alex works at Google")
are excluded, but they are not deleted; the edges preserve the history if you want it.

## Forgetting

Two mechanisms:

- **Supersession** — old facts drop out of search via `is_latest = false`.
- **Expiry** — time-bound facts get `expires_at`; a `forget_expired()` function (runs as
  a `SECURITY DEFINER` Postgres function so it can sweep across the whole table)
  **deletes** them, fired hourly by the background worker.

## Profiles

`GET /collections/{c}/profile` (`build_profile`) takes the current facts + preferences
and asks the LLM to write a short third-person summary — "Alex is a PM at Stripe who
prefers morning meetings." A rolled-up view of who/what a collection is about.

## The async + BYOK layers

- **Async** (PRD-26): extraction/relation/profile run in the **background worker**, not
  on the request — `/remember` returns instantly with a job id (poll
  `GET /extract/job/{id}`). Moving the LLM off the request path is what makes a slow or
  *local* model viable.
- **BYOK** (PRD-25/D): those LLM calls can run on a **tenant's own** OpenAI-compatible
  endpoint (their key, Azure, or self-hosted Ollama) instead of the platform key.
  `resolve_extraction(tenant)` picks the client (tenant config → global env → platform)
  and threads it through every step.

## When to use it

Every `/remember` is **2+ LLM calls** (one extraction + one relate per extracted fact),
so it is the expensive, smart path. Plain `add` / `drop` skip all of it — they just
embed and store.

- Use **`/remember`** when you want the memory to *reason* about what changed
  (preferences, evolving facts, contradictions).
- Use **`drop` / `add`** for raw documents you just want searchable.

## Where it lives in the code

| Piece | Location |
|---|---|
| Extraction / relate / profile | `app/services/memory_graph.py` |
| `/remember`, `/profile` endpoints | `app/routers/memories.py` |
| Async worker processing | `app/ingest_worker.py` (`process_extraction`) |
| Schema (`memory_type`, `is_latest`, `expires_at`, `memory_edges`) | `migrations/013_graph_relationships.sql` |
| `forget_expired()` sweep | `migrations/014_forget_expired.sql` |
| BYOK config endpoint | `app/routers/extraction_config.py` |
