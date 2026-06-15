export const VERSION = "0.2.0";
/**
 * @longmem/vercel-ai — give the Vercel AI SDK long-term memory.
 *
 * Client-side counterpart to LongMem's server memory proxy: before a chat completion,
 * retrieve relevant memories and prepend them as a system message; after the response,
 * remember the user's turn so memory grows. Depends only on the LongMem JS SDK — the
 * `ai` package is a peer you bring yourself.
 */

export interface ChatMessage {
  role: "system" | "user" | "assistant" | "tool";
  content: string;
}

/** Minimal shape of the LongMem JS client we rely on (so tests can mock it). */
export interface LongMemLike {
  search(query: string, opts?: Record<string, unknown>): Promise<Array<{ text: string }>>;
  remember(content: string, opts?: Record<string, unknown>): Promise<unknown>;
}

export interface MemoryOptions {
  collection?: string;
  limit?: number;
  minScore?: number;
  containerTag?: string;
  /** Heading placed above the injected memories. */
  heading?: string;
}

const DEFAULT_HEADING = "Relevant memories about this user/context:";

/** The most recent user message text, or undefined. */
export function lastUserMessage(messages: ChatMessage[]): string | undefined {
  for (let i = messages.length - 1; i >= 0; i--) {
    if (messages[i].role === "user" && messages[i].content) return messages[i].content;
  }
  return undefined;
}

/** Build the system message text from retrieved memories (empty string if none). */
export function buildMemoryBlock(memories: Array<{ text: string }>, heading = DEFAULT_HEADING): string {
  if (!memories.length) return "";
  return heading + "\n" + memories.map((m) => `- ${m.text}`).join("\n");
}

/**
 * Retrieve memories for the latest user turn and return `messages` with a memory system
 * message prepended (unchanged if there's nothing to add). Pure aside from the client call.
 */
export async function withMemory(
  client: LongMemLike,
  messages: ChatMessage[],
  opts: MemoryOptions = {},
): Promise<ChatMessage[]> {
  const query = lastUserMessage(messages);
  if (!query) return messages;
  const hits = await client.search(query, {
    collection: opts.collection,
    limit: opts.limit ?? 5,
    minScore: opts.minScore ?? 0.3,
    containerTag: opts.containerTag,
  });
  const block = buildMemoryBlock(hits, opts.heading);
  if (!block) return messages;
  return [{ role: "system", content: block }, ...messages];
}

/**
 * Remember the latest user turn (fire-and-forget friendly). Call after a response.
 * Swallows errors so it never breaks your chat flow.
 */
export async function rememberTurn(
  client: LongMemLike,
  messages: ChatMessage[],
  opts: { collection?: string } = {},
): Promise<void> {
  const query = lastUserMessage(messages);
  if (!query) return;
  try {
    await client.remember(query, { collection: opts.collection ?? "chat" });
  } catch {
    /* memory growth is best-effort */
  }
}
