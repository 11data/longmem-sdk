# @longmem/vercel-ai

Long-term memory for the [Vercel AI SDK](https://sdk.vercel.ai), backed by
[LongMem](https://longmem.dev). The client-side counterpart to LongMem's memory proxy:
retrieve relevant memories before a completion, remember the user turn after.

Depends only on the LongMem JS SDK — bring your own `ai` package.

```bash
npm i longmem @longmem/vercel-ai
```

## Use

```ts
import { generateText } from "ai";
import { openai } from "@ai-sdk/openai";
import { Longmem } from "longmem";
import { withMemory, rememberTurn } from "@longmem/vercel-ai";

const lm = new Longmem({ apiKey: process.env.LONGMEM_API_KEY! });

let messages = [{ role: "user", content: "what theme does Alex prefer?" }];

// inject relevant memories as a leading system message
messages = await withMemory(lm, messages, { collection: "prefs", limit: 5 });

const { text } = await generateText({ model: openai("gpt-4o-mini"), messages });

// remember the user's turn so memory grows
await rememberTurn(lm, messages, { collection: "chat" });
```

## API

- `withMemory(client, messages, opts?)` → messages with a memory system message
  prepended (unchanged if nothing relevant). `opts`: `collection`, `limit`, `minScore`,
  `containerTag`, `heading`.
- `rememberTurn(client, messages, opts?)` → stores the latest user turn via
  `/remember`; never throws.
- `lastUserMessage(messages)` / `buildMemoryBlock(hits, heading?)` — the pure helpers.

License: MIT.
