import { test } from "node:test";
import assert from "node:assert";
import { Longmem, LongmemAPIError, LongmemError } from "../dist/index.js";

function mockFetch(handler) {
  const calls = [];
  global.fetch = async (url, init) => {
    calls.push({ url, init });
    const { status, body } = handler({ url, init });
    return {
      ok: status >= 200 && status < 300,
      status,
      text: async () => (typeof body === "string" ? body : JSON.stringify(body)),
    };
  };
  return calls;
}

test("requires api key", () => {
  delete process.env.LONGMEM_API_KEY;
  assert.throws(() => new Longmem(), LongmemError);
});

test("reads env key + strips trailing slash", () => {
  process.env.LONGMEM_API_KEY = "mv_env";
  process.env.LONGMEM_BASE_URL = "https://dev.longmem.dev/";
  const c = new Longmem();
  assert.equal(c.apiKey, "mv_env");
  assert.equal(c.baseUrl, "https://dev.longmem.dev");
  delete process.env.LONGMEM_API_KEY;
  delete process.env.LONGMEM_BASE_URL;
});

test("add posts to collection with container tag", async () => {
  const calls = mockFetch(() => ({ status: 201, body: { id: "m1", text: "hi" } }));
  const m = new Longmem({ apiKey: "mv_x" });
  const rec = await m.add("hi", { collection: "prefs", importance: 0.9, containerTag: "u1" });
  assert.equal(rec.id, "m1");
  const c = calls[0];
  assert.equal(c.init.method, "POST");
  assert.ok(c.url.endsWith("/v1/memory/collections/prefs/memories"));
  assert.equal(c.init.headers.Authorization, "Bearer mv_x");
  const sent = JSON.parse(c.init.body);
  assert.equal(sent.text, "hi");
  assert.equal(sent.importance, 0.9);
  assert.equal(sent.container_tag, "u1");
});

test("search scoped vs tenant-wide", async () => {
  const calls = mockFetch(() => ({ status: 200, body: { results: [{ id: "m1", text: "dark mode", score: 0.9 }] } }));
  const m = new Longmem({ apiKey: "mv_x" });
  const hits = await m.search("theme?", { collection: "prefs" });
  assert.equal(hits[0].text, "dark mode");
  assert.ok(calls.at(-1).url.endsWith("/collections/prefs/search"));
  await m.search("theme?");
  assert.ok(calls.at(-1).url.endsWith("/v1/memory/search"));
});

test("remember sync default, async opt-out", async () => {
  const calls = mockFetch(() => ({ status: 200, body: { created: 1 } }));
  const m = new Longmem({ apiKey: "mv_x" });
  await m.remember("Alex moved to Stripe", { collection: "people" });
  assert.ok(calls.at(-1).url.endsWith("/collections/people/remember?sync=true"));
  await m.remember("bg", { collection: "people", sync: false });
  assert.ok(calls.at(-1).url.endsWith("/collections/people/remember"));
});

test("collections + profile", async () => {
  mockFetch(() => ({ status: 200, body: [{ name: "people", memory_count: 3 }] }));
  const m = new Longmem({ apiKey: "mv_x" });
  assert.equal((await m.collections())[0].name, "people");
  mockFetch(() => ({ status: 200, body: { profile: "Alex works at Stripe.", based_on: 5 } }));
  assert.equal((await m.profile("people")).based_on, 5);
});

test("api error throws with status", async () => {
  mockFetch(() => ({ status: 403, body: { detail: "read-only" } }));
  const m = new Longmem({ apiKey: "mv_ro" });
  await assert.rejects(() => m.add("x"), (e) => e instanceof LongmemAPIError && e.status === 403);
});

test("update sends PATCH with only set fields", async () => {
  const calls = mockFetch(() => ({ status: 200, body: { id: "m1", text: "new" } }));
  const m = new Longmem({ apiKey: "mv_x" });
  const rec = await m.update("m1", { collection: "notes", text: "new" });
  assert.equal(rec.text, "new");
  const c = calls.at(-1);
  assert.equal(c.init.method, "PATCH");
  assert.ok(c.url.endsWith("/collections/notes/memories/m1"));
  assert.deepEqual(JSON.parse(c.init.body), { text: "new" });
  await assert.rejects(() => m.update("m1"), LongmemError);
});

// ── transient-error retry ─────────────────────────────────────────────────────
// Queue of responses returned in order; each may carry `retryAfter` (seconds) or throw.
function seqFetch(responses) {
  const calls = [];
  global.fetch = async (url, init) => {
    const r = responses[Math.min(calls.length, responses.length - 1)];
    calls.push({ url, init });
    if (r.throw) throw new Error("network down");
    const headers = { get: (k) => (k.toLowerCase() === "retry-after" && r.retryAfter != null ? String(r.retryAfter) : null) };
    return {
      ok: r.status >= 200 && r.status < 300,
      status: r.status,
      headers,
      text: async () => (typeof r.body === "string" ? r.body : JSON.stringify(r.body ?? {})),
    };
  };
  return calls;
}

test("retries on 503 then succeeds", async () => {
  const calls = seqFetch([{ status: 503, body: { detail: "busy" } }, { status: 200, body: { results: [] } }]);
  const slept = [];
  const m = new Longmem({ apiKey: "mv_x", _sleep: async (ms) => { slept.push(ms); } });
  await m.search("hi");
  assert.equal(calls.length, 2);
  assert.equal(slept.length, 1);
});

test("retry honors Retry-After (seconds -> ms)", async () => {
  const slept = [];
  seqFetch([{ status: 429, body: { detail: "slow" }, retryAfter: 3 }, { status: 200, body: { results: [] } }]);
  const m = new Longmem({ apiKey: "mv_x", _sleep: async (ms) => { slept.push(ms); } });
  await m.search("hi");
  assert.deepEqual(slept, [3000]);
});

test("gives up after maxRetries and throws", async () => {
  const calls = seqFetch([{ status: 503, body: { detail: "down" } }]);
  const slept = [];
  const m = new Longmem({ apiKey: "mv_x", maxRetries: 2, _sleep: async (ms) => { slept.push(ms); } });
  await assert.rejects(() => m.add("x"), (e) => e instanceof LongmemAPIError && e.status === 503);
  assert.equal(calls.length, 3); // initial + 2 retries
  assert.equal(slept.length, 2);
});

test("4xx is not retried", async () => {
  const calls = seqFetch([{ status: 403, body: { detail: "read-only" } }]);
  const slept = [];
  const m = new Longmem({ apiKey: "mv_x", _sleep: async (ms) => { slept.push(ms); } });
  await assert.rejects(() => m.add("x"), LongmemAPIError);
  assert.equal(calls.length, 1);
  assert.equal(slept.length, 0);
});

test("retries disabled with maxRetries 0", async () => {
  const calls = seqFetch([{ status: 503, body: { detail: "down" } }]);
  const m = new Longmem({ apiKey: "mv_x", maxRetries: 0, _sleep: async () => {} });
  await assert.rejects(() => m.add("x"), LongmemAPIError);
  assert.equal(calls.length, 1);
});

test("retries on network error then succeeds", async () => {
  const calls = seqFetch([{ throw: true }, { status: 200, body: { results: [] } }]);
  const slept = [];
  const m = new Longmem({ apiKey: "mv_x", _sleep: async (ms) => { slept.push(ms); } });
  await m.search("hi");
  assert.equal(calls.length, 2);
  assert.equal(slept.length, 1);
});

// ── addMany (bulk) ─────────────────────────────────────────────────────────────
test("addMany posts to bulk with strings and objects", async () => {
  const calls = mockFetch(() => ({ status: 201, body: { created: 2, ids: ["a", "b"] } }));
  const m = new Longmem({ apiKey: "mv_x" });
  const out = await m.addMany(["first", { text: "second", importance: 0.9, metadata: { k: "v" } }],
    { collection: "imp", containerTag: "user-1" });
  assert.equal(calls.length, 1);
  const c = calls[0];
  assert.equal(c.init.method, "POST");
  assert.ok(c.url.endsWith("/v1/memory/collections/imp/memories/bulk"));
  const sent = JSON.parse(c.init.body);
  assert.equal(sent.length, 2);
  assert.deepEqual(sent[0], { text: "first", importance: 0.7, category: "other", source: "sdk-js", metadata: {}, container_tag: "user-1" });
  assert.equal(sent[1].text, "second");
  assert.equal(sent[1].importance, 0.9);
  assert.deepEqual(sent[1].metadata, { k: "v" });
  assert.equal(sent[1].container_tag, "user-1");
  assert.deepEqual(out, { created: 2, ids: ["a", "b"] });
});

test("addMany chunks over 100", async () => {
  const calls = mockFetch(() => ({ status: 201, body: { created: 100, ids: [] } }));
  const m = new Longmem({ apiKey: "mv_x" });
  const items = Array.from({ length: 250 }, (_, i) => `item ${i}`);
  const out = await m.addMany(items, { collection: "big" });
  assert.equal(calls.length, 3); // 100,100,50
  assert.deepEqual(calls.map((c) => JSON.parse(c.init.body).length), [100, 100, 50]);
  assert.ok(calls.every((c) => c.url.endsWith("/memories/bulk")));
  assert.equal(out.created, 300);
});

test("addMany rejects an object without text", async () => {
  const m = new Longmem({ apiKey: "mv_x" });
  await assert.rejects(() => m.addMany([{ metadata: { k: "v" } }]), LongmemError);
});

// ── get / delete / deleteCollection / forget ──────────────────────────────────
test("get fetches a memory by id", async () => {
  const calls = mockFetch(() => ({ status: 200, body: { id: "m1", text: "hi" } }));
  const m = new Longmem({ apiKey: "mv_x" });
  const rec = await m.get("m1", { collection: "notes" });
  assert.equal(calls[0].init.method, "GET");
  assert.ok(calls[0].url.endsWith("/v1/memory/collections/notes/memories/m1"));
  assert.equal(rec.id, "m1");
});

test("delete removes a memory by id", async () => {
  const calls = mockFetch(() => ({ status: 204, body: "" }));
  const m = new Longmem({ apiKey: "mv_x" });
  await m.delete("m1", { collection: "notes" });
  assert.equal(calls[0].init.method, "DELETE");
  assert.ok(calls[0].url.endsWith("/collections/notes/memories/m1"));
});

test("deleteCollection removes a whole collection", async () => {
  const calls = mockFetch(() => ({ status: 204, body: "" }));
  const m = new Longmem({ apiKey: "mv_x" });
  await m.deleteCollection("notes");
  assert.equal(calls[0].init.method, "DELETE");
  assert.ok(calls[0].url.endsWith("/v1/memory/collections/notes"));
});

test("forget posts query/min_score/limit", async () => {
  const calls = mockFetch(() => ({ status: 200, body: { deleted: 3 } }));
  const m = new Longmem({ apiKey: "mv_x" });
  const out = await m.forget("project Icarus", { collection: "notes", minScore: 0.6, limit: 5 });
  const c = calls[0];
  assert.equal(c.init.method, "POST");
  assert.ok(c.url.endsWith("/collections/notes/forget"));
  assert.deepEqual(JSON.parse(c.init.body), { query: "project Icarus", min_score: 0.6, limit: 5 });
  assert.equal(out.deleted, 3);
});

test("related GETs neighbours with query params", async () => {
  const calls = mockFetch(() => ({ status: 200, body: { results: [{ id: "m2", text: "near", score: 0.8 }] } }));
  const m = new Longmem({ apiKey: "mv_x" });
  const out = await m.related("m1", { collection: "notes", limit: 3, minScore: 0.5 });
  const c = calls[0];
  assert.equal(c.init.method, "GET");
  assert.ok(c.url.endsWith("/collections/notes/memories/m1/related?limit=3&min_score=0.5"));
  assert.equal(out[0].id, "m2");
});

test("dedup posts threshold/dry_run", async () => {
  const calls = mockFetch(() => ({ status: 200, body: { deleted: 0, dry_run: false } }));
  const m = new Longmem({ apiKey: "mv_x" });
  await m.dedup({ collection: "notes", threshold: 0.9, dryRun: false });
  const c = calls[0];
  assert.ok(c.url.endsWith("/collections/notes/dedup"));
  assert.deepEqual(JSON.parse(c.init.body), { threshold: 0.9, dry_run: false });
});

test("contradictions GET returns list", async () => {
  const calls = mockFetch(() => ({ status: 200, body: { contradictions: [{ relation: "updates" }] } }));
  const m = new Longmem({ apiKey: "mv_x" });
  const out = await m.contradictions({ collection: "notes", limit: 50 });
  assert.ok(calls[0].url.endsWith("/collections/notes/contradictions?limit=50"));
  assert.equal(out[0].relation, "updates");
});

test("pin posts pinned", async () => {
  const calls = mockFetch(() => ({ status: 200, body: { id: "m1", pinned: true } }));
  const m = new Longmem({ apiKey: "mv_x" });
  const out = await m.pin("m1", { collection: "notes" });
  assert.ok(calls[0].url.endsWith("/collections/notes/memories/m1/pin"));
  assert.deepEqual(JSON.parse(calls[0].init.body), { pinned: true });
  assert.equal(out.pinned, true);
});

test("archive posts archived", async () => {
  const calls = mockFetch(() => ({ status: 200, body: { id: "m1", archived: true } }));
  const m = new Longmem({ apiKey: "mv_x" });
  const out = await m.archive("m1", { collection: "notes" });
  assert.ok(calls[0].url.endsWith("/collections/notes/memories/m1/archive"));
  assert.deepEqual(JSON.parse(calls[0].init.body), { archived: true });
  assert.equal(out.archived, true);
});

test("archiveStale posts older_than_days/dry_run", async () => {
  const calls = mockFetch(() => ({ status: 200, body: { would_archive: 4, dry_run: true } }));
  const m = new Longmem({ apiKey: "mv_x" });
  const out = await m.archiveStale({ collection: "notes", olderThanDays: 30 });
  assert.ok(calls[0].url.endsWith("/collections/notes/archive-stale"));
  assert.deepEqual(JSON.parse(calls[0].init.body), { older_than_days: 30, dry_run: true });
  assert.equal(out.would_archive, 4);
});

test("health gets the collection health summary", async () => {
  const calls = mockFetch(() => ({ status: 200, body: { exists: true, total: 10, stale: 2, needs_attention: 3 } }));
  const m = new Longmem({ apiKey: "mv_x" });
  const out = await m.health({ collection: "notes", staleDays: 30 });
  assert.equal(calls[0].init.method, "GET");
  assert.ok(calls[0].url.endsWith("/collections/notes/health?stale_days=30"));
  assert.equal(out.total, 10);
  assert.equal(out.needs_attention, 3);
});

test("list memories + move memory", async () => {
  const m = new Longmem({ apiKey: "mv_x" });
  let calls = mockFetch(() => ({ status: 200, body: [{ id: "m1", text: "a" }, { id: "m2", text: "b" }] }));
  const out = await m.listMemories({ collection: "notes", limit: 10, offset: 5, includeArchived: true });
  assert.equal(calls[0].init.method, "GET");
  assert.ok(calls[0].url.endsWith("/collections/notes/memories?limit=10&offset=5&include_archived=true"));
  assert.equal(out.length, 2);

  calls = mockFetch(() => ({ status: 200, body: { moved: true } }));
  const res = await m.move("m1", { collection: "notes", toCollection: "archive" });
  assert.equal(calls[0].init.method, "POST");
  assert.ok(calls[0].url.endsWith("/collections/notes/memories/m1/move"));
  assert.equal(JSON.parse(calls[0].init.body).to_collection, "archive");
  assert.equal(res.moved, true);
});

test("summary gets the board-report briefing", async () => {
  const calls = mockFetch(() => ({ status: 200, body: { collection: "board", summary: "Revenue up.",
    themes: ["revenue"], based_on: 3, generated_at: "2026-06-14T00:00:00Z" } }));
  const m = new Longmem({ apiKey: "mv_x" });
  const out = await m.summary({ collection: "board", limit: 20 });
  assert.equal(calls[0].init.method, "GET");
  assert.ok(calls[0].url.endsWith("/collections/board/summary?limit=20"));
  assert.equal(out.summary, "Revenue up.");
  assert.deepEqual(out.themes, ["revenue"]);
  assert.equal(out.based_on, 3);
});

test("createConnection posts provider/config/credentials", async () => {
  const calls = mockFetch(() => ({ status: 201, body: { id: "c1", provider: "notion", status: "active" } }));
  const m = new Longmem({ apiKey: "mv_x" });
  const out = await m.createConnection("notion", { name: "docs", collection: "kb",
    config: { database_id: "db1" }, credentials: { token: "secret" } });
  const c = calls[0];
  assert.equal(c.init.method, "POST");
  assert.ok(c.url.endsWith("/v1/memory/connections"));
  const sent = JSON.parse(c.init.body);
  assert.equal(sent.provider, "notion");
  assert.equal(sent.collection, "kb");
  assert.deepEqual(sent.config, { database_id: "db1" });
  assert.deepEqual(sent.credentials, { token: "secret" });
  assert.equal(sent.name, "docs");
  assert.equal(out.id, "c1");
});

test("listConnections + getConnection", async () => {
  const m = new Longmem({ apiKey: "mv_x" });
  let calls = mockFetch(() => ({ status: 200, body: [{ id: "c1", provider: "slack" }] }));
  const lst = await m.listConnections();
  assert.ok(calls.at(-1).url.endsWith("/v1/memory/connections"));
  assert.equal(lst[0].id, "c1");
  calls = mockFetch(() => ({ status: 200, body: { id: "c1", provider: "slack" } }));
  const one = await m.getConnection("c1");
  assert.ok(calls.at(-1).url.endsWith("/v1/memory/connections/c1"));
  assert.equal(one.provider, "slack");
});

test("syncConnection + connectionRuns + deleteConnection", async () => {
  const m = new Longmem({ apiKey: "mv_x" });
  let calls = mockFetch(() => ({ status: 200, body: { synced: 3, status: "active" } }));
  const s = await m.syncConnection("c1");
  assert.equal(calls.at(-1).init.method, "POST");
  assert.ok(calls.at(-1).url.endsWith("/v1/memory/connections/c1/sync"));
  assert.equal(s.synced, 3);
  calls = mockFetch(() => ({ status: 200, body: [{ id: "r1", status: "active", synced_count: 3 }] }));
  const runs = await m.connectionRuns("c1", { limit: 5 });
  assert.ok(calls.at(-1).url.endsWith("/v1/memory/connections/c1/runs?limit=5"));
  assert.equal(runs[0].status, "active");
  calls = mockFetch(() => ({ status: 204, body: "" }));
  await m.deleteConnection("c1");
  assert.equal(calls.at(-1).init.method, "DELETE");
  assert.ok(calls.at(-1).url.endsWith("/v1/memory/connections/c1"));
});

test("connectorHealth + connectorStatus (admin)", async () => {
  const m = new Longmem({ apiKey: "mv_admin" });
  let calls = mockFetch(() => ({ status: 200, body: [{ provider: "slack", runs: 4, errors: 1, last_run: "2026-06-14T00:00:00Z" }] }));
  const health = await m.connectorHealth({ hours: 48 });
  assert.equal(calls.at(-1).init.method, "GET");
  assert.ok(calls.at(-1).url.endsWith("/v1/memory/admin/connectors?hours=48"));
  assert.equal(health[0].provider, "slack");
  assert.equal(health[0].errors, 1);
  calls = mockFetch(() => ({ status: 200, body: [{ status: "active", n: 5 }, { status: "paused", n: 2 }] }));
  const status = await m.connectorStatus();
  assert.ok(calls.at(-1).url.endsWith("/v1/memory/admin/connectors/status"));
  const by = Object.fromEntries(status.map((r) => [r.status, r.n]));
  assert.equal(by.paused, 2);
});

test("adminMemoryHealth (fleet hygiene)", async () => {
  const m = new Longmem({ apiKey: "mv_admin" });
  const calls = mockFetch(() => ({ status: 200, body: { total: 100, current: 90, archived: 5,
    stale: 8, expired: 2, supersessions: 3, needs_attention: 13 } }));
  const out = await m.adminMemoryHealth();
  assert.equal(calls.at(-1).init.method, "GET");
  assert.ok(calls.at(-1).url.endsWith("/v1/memory/admin/memory-health"));
  assert.equal(out.total, 100);
  assert.equal(out.needs_attention, 13);
});

test("exportAccount + importMemories (portability)", async () => {
  const m = new Longmem({ apiKey: "mv_admin" });
  let calls = mockFetch(() => ({ status: 200, body: { tenant: { name: "acme" }, collections: [],
    memories: [{ text: "a" }], exported_at: "2026-06-14T00:00:00Z", truncated: false } }));
  const dump = await m.exportAccount();
  assert.equal(calls.at(-1).init.method, "GET");
  assert.ok(calls.at(-1).url.endsWith("/v1/memory/admin/export"));
  assert.equal(dump.memories[0].text, "a");

  calls = mockFetch(() => ({ status: 200, body: { imported: 1, skipped: 0, collections: ["restored"] } }));
  const out = await m.importMemories(dump.memories, { intoCollection: "restored" });
  assert.equal(calls.at(-1).init.method, "POST");
  assert.ok(calls.at(-1).url.endsWith("/v1/memory/admin/import"));
  const sent = JSON.parse(calls.at(-1).init.body);
  assert.equal(sent.into_collection, "restored");
  assert.equal(sent.memories[0].text, "a");
  assert.equal(out.imported, 1);
  assert.deepEqual(out.collections, ["restored"]);
});
