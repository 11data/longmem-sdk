export const VERSION = "0.2.0";
/**
 * LongMem — the privacy-first memory API for AI agents.
 *
 * ```ts
 * import { Longmem } from "longmem";
 * const mem = new Longmem();                  // reads LONGMEM_API_KEY
 * await mem.add("Alex prefers dark mode", { collection: "prefs" });
 * console.log(await mem.search("what theme does Alex like?"));
 * ```
 *
 * Zero runtime dependencies — uses the global `fetch` (Node 18+, Deno, browsers,
 * Bun, edge runtimes).
 */

const DEFAULT_BASE_URL = "https://longmem.dev";

// Transient HTTP statuses worth retrying (rate-limit + transient server/proxy errors).
const RETRY_STATUSES = new Set([429, 500, 502, 503, 504]);

// Server caps a bulk request at 100 memories; addMany() chunks to this.
const BULK_CAP = 100;

const defaultSleep = (ms: number): Promise<void> => new Promise((r) => setTimeout(r, ms));

/** Parse a Retry-After header to milliseconds. Supports the integer-seconds form; the
 *  HTTP-date form is ignored (we fall back to exponential backoff). */
function parseRetryAfter(value: string | null | undefined): number | null {
  if (!value) return null;
  const secs = Number(value.trim());
  return Number.isFinite(secs) && secs >= 0 ? secs * 1000 : null;
}

export class LongmemError extends Error {}

export class LongmemAPIError extends LongmemError {
  status: number;
  body: string;
  constructor(status: number, message: string, body = "") {
    super(`LongMem API error ${status}: ${message}`);
    this.name = "LongmemAPIError";
    this.status = status;
    this.body = body;
  }
}

export interface LongmemOptions {
  apiKey?: string;
  baseUrl?: string;
  /** per-request timeout in ms (default 30000) */
  timeout?: number;
  /** retries for transient failures (429/5xx/network) with exponential backoff (default 2; 0 disables) */
  maxRetries?: number;
  /** initial backoff in ms, doubles each retry (default 500) */
  backoffBase?: number;
  /** backoff ceiling in ms (default 8000) */
  backoffCap?: number;
  /** @internal — injectable sleep for tests */
  _sleep?: (ms: number) => Promise<void>;
}

export interface Memory {
  id: string;
  text: string;
  importance: number;
  category: string;
  source: string;
  metadata: Record<string, unknown>;
  images?: unknown[];
  /** the agent identity that wrote this memory (provenance), if known */
  created_by?: { id: string | null; label: string | null } | null;
  created_at: string;
  updated_at: string;
}

export interface SearchHit {
  id: string;
  text: string;
  category: string;
  importance: number;
  score: number;
  source: string;
  metadata: Record<string, unknown>;
  images?: unknown[];
  created_at: string;
  collection?: string | null;
}

export interface Collection {
  id: string;
  name: string;
  memory_count?: number;
  [k: string]: unknown;
}

export interface AddOptions {
  collection?: string;
  importance?: number;
  category?: string;
  metadata?: Record<string, unknown>;
  source?: string;
  containerTag?: string;
}

/** A per-item entry for addMany(): `text` required, the rest optional and overriding the
 *  call-level defaults. */
export interface AddItem {
  text: string;
  importance?: number;
  category?: string;
  metadata?: Record<string, unknown>;
  source?: string;
  containerTag?: string;
}

/** Call-level defaults for addMany() (applied to any item that doesn't set the field). */
export interface AddManyOptions {
  collection?: string;
  importance?: number;
  category?: string;
  source?: string;
  containerTag?: string;
}

export interface SearchOptions {
  collection?: string;
  limit?: number;
  minScore?: number;
  mode?: "hybrid" | "vector" | "text";
  category?: string;
  containerTag?: string;
}

function envGet(name: string): string | undefined {
  // works under Node/Bun/Deno without assuming `process` exists
  const g = globalThis as unknown as { process?: { env?: Record<string, string | undefined> } };
  return g.process?.env?.[name];
}

export class Longmem {
  readonly apiKey: string;
  readonly baseUrl: string;
  readonly timeout: number;
  readonly maxRetries: number;
  readonly backoffBase: number;
  readonly backoffCap: number;
  private readonly sleep: (ms: number) => Promise<void>;

  constructor(opts: LongmemOptions = {}) {
    const key = opts.apiKey ?? envGet("LONGMEM_API_KEY");
    if (!key) {
      throw new LongmemError(
        "No API key. Pass { apiKey } or set the LONGMEM_API_KEY environment variable.",
      );
    }
    this.apiKey = key;
    this.baseUrl = (opts.baseUrl ?? envGet("LONGMEM_BASE_URL") ?? DEFAULT_BASE_URL).replace(/\/+$/, "");
    this.timeout = opts.timeout ?? 30000;
    this.maxRetries = Math.max(0, opts.maxRetries ?? 2);
    this.backoffBase = opts.backoffBase ?? 500;
    this.backoffCap = opts.backoffCap ?? 8000;
    this.sleep = opts._sleep ?? defaultSleep;
  }

  private backoff(attempt: number, retryAfterMs: number | null): number {
    if (retryAfterMs != null) return Math.min(retryAfterMs, this.backoffCap);
    return Math.min(this.backoffBase * 2 ** attempt, this.backoffCap);
  }

  private async request<T>(method: string, path: string, body?: unknown): Promise<T> {
    // Retry transient failures (network errors + 429/5xx) with exponential backoff.
    for (let attempt = 0; ; attempt++) {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), this.timeout);
      let res: Response;
      try {
        res = await fetch(`${this.baseUrl}${path}`, {
          method,
          headers: {
            Authorization: `Bearer ${this.apiKey}`,
            Accept: "application/json",
            ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
          },
          body: body !== undefined ? JSON.stringify(body) : undefined,
          signal: controller.signal,
        });
      } catch (e) {
        if (attempt < this.maxRetries) {
          await this.sleep(this.backoff(attempt, null));
          continue;
        }
        throw new LongmemError(`Could not reach LongMem at ${this.baseUrl}: ${(e as Error).message}`);
      } finally {
        clearTimeout(timer);
      }

      if (RETRY_STATUSES.has(res.status) && attempt < this.maxRetries) {
        const ra = parseRetryAfter(res.headers?.get?.("retry-after"));
        await this.sleep(this.backoff(attempt, ra));
        continue;
      }

      const text = await res.text();
      let data: unknown = {};
      if (text) {
        try {
          data = JSON.parse(text);
        } catch {
          data = { raw: text };
        }
      }
      if (!res.ok) {
        const detail = (data as { detail?: string })?.detail ?? `HTTP ${res.status}`;
        throw new LongmemAPIError(res.status, String(detail), text);
      }
      return data as T;
    }
  }

  /** Store a memory verbatim in `collection`. */
  async add(text: string, opts: AddOptions = {}): Promise<Memory> {
    const collection = opts.collection ?? "default";
    const body: Record<string, unknown> = {
      text,
      importance: opts.importance ?? 0.7,
      category: opts.category ?? "other",
      source: opts.source ?? "sdk-js",
      metadata: opts.metadata ?? {},
    };
    if (opts.containerTag != null) body.container_tag = opts.containerTag;
    return this.request<Memory>("POST", `/v1/memory/collections/${encodeURIComponent(collection)}/memories`, body);
  }

  /** Bulk-store many memories in batched calls — far faster than looping `add()` for
   *  imports. `items` is a list of strings or per-item objects ({ text, plus optional
   *  importance/category/source/metadata/containerTag }); per-item fields fall back to the
   *  call-level defaults. Posts to the bulk endpoint in chunks of <=100 (retries apply per
   *  chunk) and returns `{ created, ids }` aggregated across chunks. */
  async addMany(items: Array<string | AddItem>, opts: AddManyOptions = {}): Promise<{ created: number; ids: string[] }> {
    const collection = opts.collection ?? "default";
    const memories = items.map((it) => {
      const m: Record<string, unknown> = typeof it === "string" ? { text: it } : { ...it };
      if (m.text == null) throw new LongmemError("each item must be a string or an object with a 'text' field");
      if (m.containerTag !== undefined) { m.container_tag = m.containerTag; delete m.containerTag; }
      m.importance ??= opts.importance ?? 0.7;
      m.category ??= opts.category ?? "other";
      m.source ??= opts.source ?? "sdk-js";
      m.metadata ??= {};
      if (m.container_tag == null && opts.containerTag != null) m.container_tag = opts.containerTag;
      return m;
    });

    let created = 0;
    const ids: string[] = [];
    for (let i = 0; i < memories.length; i += BULK_CAP) {
      const chunk = memories.slice(i, i + BULK_CAP);
      const resp = await this.request<{ created?: number; ids?: string[] }>(
        "POST", `/v1/memory/collections/${encodeURIComponent(collection)}/memories/bulk`, chunk);
      created += resp.created ?? chunk.length;
      if (Array.isArray(resp.ids)) ids.push(...resp.ids);
    }
    return { created, ids };
  }

  /** Extract typed atomic facts (graph memory) from `content` and store them. */
  async remember(content: string, opts: { collection?: string; sync?: boolean } = {}): Promise<Record<string, unknown>> {
    const collection = opts.collection ?? "default";
    const sync = opts.sync ?? true;
    const qs = sync ? "?sync=true" : "";
    return this.request("POST", `/v1/memory/collections/${encodeURIComponent(collection)}/remember${qs}`, { content });
  }

  /** Partially update a memory — only provided fields change; updating `text` re-embeds. */
  async update(memoryId: string, opts: { collection?: string; text?: string; importance?: number;
    category?: string; metadata?: Record<string, unknown> } = {}): Promise<Memory> {
    const collection = opts.collection ?? "default";
    const body: Record<string, unknown> = {};
    if (opts.text !== undefined) body.text = opts.text;
    if (opts.importance !== undefined) body.importance = opts.importance;
    if (opts.category !== undefined) body.category = opts.category;
    if (opts.metadata !== undefined) body.metadata = opts.metadata;
    if (Object.keys(body).length === 0) {
      throw new LongmemError("update() needs at least one field to change.");
    }
    return this.request<Memory>("PATCH",
      `/v1/memory/collections/${encodeURIComponent(collection)}/memories/${encodeURIComponent(memoryId)}`, body);
  }

  /** Search memories. Omit `collection` to search across all of them. */
  async search(query: string, opts: SearchOptions = {}): Promise<SearchHit[]> {
    const body: Record<string, unknown> = {
      query,
      limit: opts.limit ?? 5,
      min_score: opts.minScore ?? 0.3,
      mode: opts.mode ?? "hybrid",
    };
    if (opts.category != null) body.category = opts.category;
    if (opts.containerTag != null) body.container_tag = opts.containerTag;
    const path = opts.collection
      ? `/v1/memory/collections/${encodeURIComponent(opts.collection)}/search`
      : "/v1/memory/search";
    const resp = await this.request<{ results?: SearchHit[] }>("POST", path, body);
    return resp.results ?? [];
  }

  /** Fetch one memory by id. */
  async get(memoryId: string, opts: { collection?: string } = {}): Promise<Memory> {
    const collection = opts.collection ?? "default";
    return this.request<Memory>("GET",
      `/v1/memory/collections/${encodeURIComponent(collection)}/memories/${encodeURIComponent(memoryId)}`);
  }

  /** List a collection's memories, newest first (pinned first). Soft-archived memories are
   * hidden unless `includeArchived` is true. */
  async listMemories(opts: { collection?: string; limit?: number; offset?: number; includeArchived?: boolean } = {}): Promise<Memory[]> {
    const collection = opts.collection ?? "default";
    const qs = `?limit=${opts.limit ?? 50}&offset=${opts.offset ?? 0}` +
      `&include_archived=${opts.includeArchived ? "true" : "false"}`;
    const resp = await this.request<Memory[]>("GET",
      `/v1/memory/collections/${encodeURIComponent(collection)}/memories${qs}`);
    return Array.isArray(resp) ? resp : [];
  }

  /** Move a memory to another collection (the target is created if needed). */
  async move(memoryId: string, opts: { collection?: string; toCollection: string }): Promise<Record<string, unknown>> {
    const collection = opts.collection ?? "default";
    return this.request("POST",
      `/v1/memory/collections/${encodeURIComponent(collection)}/memories/${encodeURIComponent(memoryId)}/move`,
      { to_collection: opts.toCollection });
  }

  /** Delete one memory by id (also removes its stored files). */
  async delete(memoryId: string, opts: { collection?: string } = {}): Promise<Record<string, unknown>> {
    const collection = opts.collection ?? "default";
    return this.request("DELETE",
      `/v1/memory/collections/${encodeURIComponent(collection)}/memories/${encodeURIComponent(memoryId)}`);
  }

  /** Delete a whole collection and every memory in it. Destructive and irreversible. */
  async deleteCollection(collection: string): Promise<Record<string, unknown>> {
    return this.request("DELETE", `/v1/memory/collections/${encodeURIComponent(collection)}`);
  }

  /** Delete memories that semantically match `query` above `minScore` — "forget what I
   *  said about X" without ids. Returns `{ deleted }`. Destructive; start with a high
   *  minScore. */
  async forget(query: string,
    opts: { collection?: string; minScore?: number; limit?: number } = {}): Promise<{ deleted: number }> {
    const collection = opts.collection ?? "default";
    return this.request("POST", `/v1/memory/collections/${encodeURIComponent(collection)}/forget`,
      { query, min_score: opts.minScore ?? 0.5, limit: opts.limit ?? 10 });
  }

  /** List the collections this key can see. */
  async collections(): Promise<Collection[]> {
    const resp = await this.request<Collection[] | { collections?: Collection[] }>("GET", "/v1/memory/collections");
    return Array.isArray(resp) ? resp : resp.collections ?? [];
  }

  /** Get the LLM-built profile summary for a collection (graph memory). */
  async profile(collection: string): Promise<{ profile: string; based_on: number }> {
    return this.request("GET", `/v1/memory/collections/${encodeURIComponent(collection)}/profile`);
  }

  // ── intelligent memory ───────────────────────────────────────────────────────

  /** Memories semantically related to `memoryId` — its nearest neighbours by embedding,
   *  excluding itself, archived, and superseded rows. */
  async related(memoryId: string,
    opts: { collection?: string; limit?: number; minScore?: number } = {}): Promise<SearchHit[]> {
    const collection = opts.collection ?? "default";
    const path = `/v1/memory/collections/${encodeURIComponent(collection)}/memories/`
      + `${encodeURIComponent(memoryId)}/related?limit=${opts.limit ?? 5}&min_score=${opts.minScore ?? 0.0}`;
    const resp = await this.request<{ results?: SearchHit[] }>("GET", path);
    return resp.results ?? [];
  }

  /** Find near-identical memories (cosine >= `threshold`) and, unless `dryRun`, consolidate
   *  each cluster to one keeper. Pinned memories are always kept. */
  async dedup(opts: { collection?: string; threshold?: number; dryRun?: boolean } = {}): Promise<Record<string, unknown>> {
    const collection = opts.collection ?? "default";
    return this.request("POST", `/v1/memory/collections/${encodeURIComponent(collection)}/dedup`,
      { threshold: opts.threshold ?? 0.95, dry_run: opts.dryRun ?? true });
  }

  /** Where the current truth changed: each `{ current, superseded }` pair from graph
   *  supersession, newest first. */
  async contradictions(opts: { collection?: string; limit?: number } = {}): Promise<Record<string, unknown>[]> {
    const collection = opts.collection ?? "default";
    const resp = await this.request<{ contradictions?: Record<string, unknown>[] }>(
      "GET", `/v1/memory/collections/${encodeURIComponent(collection)}/contradictions?limit=${opts.limit ?? 100}`);
    return resp.contradictions ?? [];
  }

  /** Pin (or unpin) a memory — pinned memories are always kept by dedup and rank higher. */
  async pin(memoryId: string, opts: { collection?: string; pinned?: boolean } = {}): Promise<Memory> {
    const collection = opts.collection ?? "default";
    return this.request<Memory>("POST",
      `/v1/memory/collections/${encodeURIComponent(collection)}/memories/${encodeURIComponent(memoryId)}/pin`,
      { pinned: opts.pinned ?? true });
  }

  /** Archive (or restore) a memory — archived memories drop out of default search and
   *  listing but stay restorable. */
  async archive(memoryId: string, opts: { collection?: string; archived?: boolean } = {}): Promise<Memory> {
    const collection = opts.collection ?? "default";
    return this.request<Memory>("POST",
      `/v1/memory/collections/${encodeURIComponent(collection)}/memories/${encodeURIComponent(memoryId)}/archive`,
      { archived: opts.archived ?? true });
  }

  /** Bulk-archive memories not updated in `olderThanDays` days (skipping pinned). `dryRun`
   *  (default) returns `{ would_archive }` without changing anything. */
  async archiveStale(opts: { collection?: string; olderThanDays?: number; dryRun?: boolean } = {}): Promise<Record<string, unknown>> {
    const collection = opts.collection ?? "default";
    return this.request("POST", `/v1/memory/collections/${encodeURIComponent(collection)}/archive-stale`,
      { older_than_days: opts.olderThanDays ?? 90, dry_run: opts.dryRun ?? true });
  }

  /** Memory-health summary for a collection: `{ total, current, archived, pinned, stale,
   * expired, supersessions, categories, needs_attention }` — cheap counts for spotting drift
   * in a shared collection. Returns `{ exists: false }` if the collection is unknown. */
  async health(opts: { collection?: string; staleDays?: number } = {}): Promise<Record<string, unknown>> {
    const collection = opts.collection ?? "default";
    return this.request("GET",
      `/v1/memory/collections/${encodeURIComponent(collection)}/health?stale_days=${opts.staleDays ?? 90}`);
  }

  /** Board-report briefing of a collection: `{ summary, themes, based_on, generated_at }` — one
   * bounded, cached LLM call over the top `limit` memories (by importance + recency). The
   * Reporting-agent view: one agent's writes become another's briefing. */
  async summary(opts: { collection?: string; limit?: number } = {}): Promise<Record<string, unknown>> {
    const collection = opts.collection ?? "default";
    return this.request("GET",
      `/v1/memory/collections/${encodeURIComponent(collection)}/summary?limit=${opts.limit ?? 50}`);
  }

  // ── managed connectors ───────────────────────────────────────────────────────

  /** Create a managed connection that LongMem syncs server-side. `credentials` (e.g.
   *  `{ token }`) are encrypted at rest and never returned. */
  async createConnection(provider: string, opts: { name?: string; collection?: string;
    containerTag?: string; config?: Record<string, unknown>; credentials?: Record<string, unknown> } = {}): Promise<Record<string, unknown>> {
    const body: Record<string, unknown> = {
      provider, collection: opts.collection ?? "default",
      config: opts.config ?? {}, credentials: opts.credentials ?? {},
    };
    if (opts.name != null) body.name = opts.name;
    if (opts.containerTag != null) body.container_tag = opts.containerTag;
    return this.request("POST", "/v1/memory/connections", body);
  }

  /** List this tenant's connections (no credentials). */
  async listConnections(): Promise<Record<string, unknown>[]> {
    const resp = await this.request<Record<string, unknown>[] | { connections?: Record<string, unknown>[] }>(
      "GET", "/v1/memory/connections");
    return Array.isArray(resp) ? resp : resp.connections ?? [];
  }

  /** Fetch one connection by id (no credentials). */
  async getConnection(connectionId: string): Promise<Record<string, unknown>> {
    return this.request("GET", `/v1/memory/connections/${encodeURIComponent(connectionId)}`);
  }

  /** Remove a connection. Memories it already synced are kept. */
  async deleteConnection(connectionId: string): Promise<Record<string, unknown>> {
    return this.request("DELETE", `/v1/memory/connections/${encodeURIComponent(connectionId)}`);
  }

  /** Trigger a server-side sync now — `{ synced, cursor, status }` or `{ status: "error", error }`. */
  async syncConnection(connectionId: string): Promise<Record<string, unknown>> {
    return this.request("POST", `/v1/memory/connections/${encodeURIComponent(connectionId)}/sync`);
  }

  /** Recent sync runs for a connection (newest first). */
  async connectionRuns(connectionId: string, opts: { limit?: number } = {}): Promise<Record<string, unknown>[]> {
    const resp = await this.request<Record<string, unknown>[] | { runs?: Record<string, unknown>[] }>(
      "GET", `/v1/memory/connections/${encodeURIComponent(connectionId)}/runs?limit=${opts.limit ?? 20}`);
    return Array.isArray(resp) ? resp : resp.runs ?? [];
  }

  // --- operator / admin (require an admin-flagged API key) ---

  /** Admin: cross-tenant connector-sync health over the last `hours` —
   * `[{ provider, runs, errors, last_run }]`. Requires an admin-flagged key (else 403). */
  async connectorHealth(opts: { hours?: number } = {}): Promise<Record<string, unknown>[]> {
    const resp = await this.request<Record<string, unknown>[]>(
      "GET", `/v1/memory/admin/connectors?hours=${opts.hours ?? 24}`);
    return Array.isArray(resp) ? resp : [];
  }

  /** Admin: cross-tenant connection counts by status — `[{ status, n }]` for
   * active/error/paused so auto-paused connectors surface. Requires an admin-flagged key (else 403). */
  async connectorStatus(): Promise<Record<string, unknown>[]> {
    const resp = await this.request<Record<string, unknown>[]>(
      "GET", "/v1/memory/admin/connectors/status");
    return Array.isArray(resp) ? resp : [];
  }

  /** Admin: fleet-wide memory hygiene across all collections — `{ total, current, archived,
   * stale, expired, supersessions, needs_attention }`. Cross-tenant companion to `health`.
   * Requires an admin-flagged key (else 403). */
  async adminMemoryHealth(): Promise<Record<string, unknown>> {
    return this.request<Record<string, unknown>>("GET", "/v1/memory/admin/memory-health");
  }

  // --- portability: own your knowledge, move it off any vendor ---

  /** Export this tenant's full knowledge base — `{ tenant, collections, memories, exported_at,
   * truncated }`. Text-only (no vendor-specific vectors), so it re-imports anywhere. */
  async exportAccount(): Promise<Record<string, unknown>> {
    return this.request<Record<string, unknown>>("GET", "/v1/memory/admin/export");
  }

  /** Re-ingest an `exportAccount` dump (or any `[{ text, collection?, … }]`) into this tenant.
   * Text is re-embedded with the active model; collections are created as needed; ids are
   * reassigned. Pass `intoCollection` to collapse everything into one. Returns
   * `{ imported, skipped, collections }`. */
  async importMemories(
    memories: Record<string, unknown>[],
    opts: { collections?: Record<string, unknown>[]; intoCollection?: string } = {},
  ): Promise<{ imported: number; skipped: number; collections: string[] }> {
    const body: Record<string, unknown> = { memories };
    if (opts.collections !== undefined) body.collections = opts.collections;
    if (opts.intoCollection !== undefined) body.into_collection = opts.intoCollection;
    return this.request("POST", "/v1/memory/admin/import", body);
  }
}

export default Longmem;
