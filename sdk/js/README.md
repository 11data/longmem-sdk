# longmem — TypeScript / JavaScript SDK

Zero-dependency client for [LongMem](https://longmem.dev), the privacy-first long-term
memory API for AI agents. Works anywhere `fetch` exists — Node 18+, Bun, Deno, browsers,
and edge runtimes.

```ts
import { Longmem } from "longmem";

const mem = new Longmem();                       // reads LONGMEM_API_KEY
await mem.add("Alex prefers dark mode", { collection: "prefs" });
for (const hit of await mem.search("what theme does Alex like?")) {
  console.log(hit.score.toFixed(3), hit.text);
}
```

## Install

```
npm install longmem          # (publishing pending; until then install from source)
npm install "github:11data/longmem-sdk#workspace=sdk/js"
```

> `npm install longmem` is **coming soon** — built and tested, not yet on npm.

## Usage

```ts
import { Longmem } from "longmem";

const mem = new Longmem({ apiKey: "mv_..." });   // or set LONGMEM_API_KEY
// point at dev/self-hosted with { baseUrl } or LONGMEM_BASE_URL

await mem.add("text", { collection: "notes", importance: 0.8, metadata: { k: "v" }, containerTag: "user-1" });
await mem.addMany(["one", { text: "two", containerTag: "user-1" }], { collection: "notes" });  // bulk, chunked to 100/call
await mem.search("query");                        // across all collections
await mem.search("query", { collection: "notes", mode: "hybrid" });
await mem.update(memoryId, { collection: "notes", text: "corrected" });  // partial update, re-embeds
await mem.get(memoryId, { collection: "notes" });                        // fetch one
await mem.delete(memoryId, { collection: "notes" });                     // delete one
await mem.forget("anything about project Icarus", { collection: "notes" });  // semantic delete (destructive)
await mem.deleteCollection("scratch");                                   // drop a whole collection
await mem.remember("Alex moved from Google to Stripe", { collection: "people" });  // graph extract
await mem.profile("people");                       // LLM summary of a collection
await mem.collections();                           // list collections
```

### Intelligent memory & operations

```javascript
await mem.listMemories({ collection: "notes", limit: 50 });        // page a collection, newest first
await mem.move(memoryId, { collection: "notes", toCollection: "archive" });  // move between collections
await mem.related(memoryId, { collection: "notes" });             // nearest neighbours
await mem.contradictions({ collection: "people" });               // where the current truth changed
await mem.summary({ collection: "people" });                      // board-report briefing: summary + themes
await mem.health({ collection: "people" });                       // stale/expired/supersessions + needs_attention
await mem.dedup({ collection: "notes", dryRun: true });           // find/collapse near-duplicates
await mem.archiveStale({ collection: "notes", olderThanDays: 90, dryRun: true });  // retire stale (reversible)

// portability — your knowledge isn't locked to any vendor
const dump = await mem.exportAccount();                           // full knowledge base (text, re-embeddable)
await mem.importMemories(dump.memories, { intoCollection: "restored" });

// operator (admin-flagged key)
await mem.adminMemoryHealth();                                    // fleet-wide hygiene across all collections
```

Errors throw `LongmemAPIError` (with `.status`) for non-2xx responses, or `LongmemError`
for config/network problems. Full TypeScript types are bundled.

### Automatic retries

Transient failures — network errors and `429`/`500`/`502`/`503`/`504` responses — are
retried automatically with exponential backoff, honoring a `Retry-After` header when the
server sends one. `4xx` responses are returned immediately (never retried).

```ts
const mem = new Longmem({
  maxRetries: 2,      // up to 3 attempts total; 0 disables
  backoffBase: 500,   // ms, doubles each retry
  backoffCap: 8000,
});
```

## Why LongMem

- Hybrid search (vector + keyword), graph memory (extraction, updates/supersedes,
  forgetting), profiles, container-tag sub-scoping.
- Privacy-first: self-hostable, on-box embeddings, strict tenant isolation.
- Zero runtime dependencies; ships ESM + CJS + types.

MIT licensed. Source: https://github.com/11data/longmem-sdk
