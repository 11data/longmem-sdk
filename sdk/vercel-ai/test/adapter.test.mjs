import { test } from "node:test";
import assert from "node:assert";
import {
  lastUserMessage,
  buildMemoryBlock,
  withMemory,
  rememberTurn,
} from "../dist/index.js";

function fakeClient({ hits = [], onRemember } = {}) {
  return {
    searched: [],
    remembered: [],
    async search(query, opts) {
      this.searched.push({ query, opts });
      return hits;
    },
    async remember(content, opts) {
      this.remembered.push({ content, opts });
      if (onRemember) onRemember();
      return { created: 1 };
    },
  };
}

test("lastUserMessage finds the most recent user turn", () => {
  const msgs = [
    { role: "user", content: "first" },
    { role: "assistant", content: "reply" },
    { role: "user", content: "latest" },
  ];
  assert.equal(lastUserMessage(msgs), "latest");
  assert.equal(lastUserMessage([{ role: "assistant", content: "x" }]), undefined);
});

test("buildMemoryBlock formats hits, empty when none", () => {
  assert.equal(buildMemoryBlock([]), "");
  const block = buildMemoryBlock([{ text: "a" }, { text: "b" }]);
  assert.ok(block.includes("- a") && block.includes("- b"));
  assert.ok(block.startsWith("Relevant memories"));
});

test("withMemory prepends a system message built from retrieved memories", async () => {
  const client = fakeClient({ hits: [{ text: "Alex likes dark mode" }] });
  const msgs = [{ role: "user", content: "what theme?" }];
  const out = await withMemory(client, msgs, { collection: "prefs", limit: 3 });
  assert.equal(out.length, 2);
  assert.equal(out[0].role, "system");
  assert.ok(out[0].content.includes("Alex likes dark mode"));
  assert.equal(out[1].content, "what theme?");
  assert.equal(client.searched[0].opts.collection, "prefs");
  assert.equal(client.searched[0].opts.limit, 3);
});

test("withMemory is a no-op when there are no hits or no user message", async () => {
  const noHits = fakeClient({ hits: [] });
  const msgs = [{ role: "user", content: "hi" }];
  assert.deepEqual(await withMemory(noHits, msgs), msgs);
  const onlyAssistant = [{ role: "assistant", content: "hi" }];
  assert.deepEqual(await withMemory(fakeClient(), onlyAssistant), onlyAssistant);
});

test("rememberTurn stores the user turn and swallows errors", async () => {
  const client = fakeClient();
  await rememberTurn(client, [{ role: "user", content: "remember me" }], { collection: "chat" });
  assert.equal(client.remembered[0].content, "remember me");
  assert.equal(client.remembered[0].opts.collection, "chat");

  const boom = fakeClient({ onRemember: () => { throw new Error("down"); } });
  await rememberTurn(boom, [{ role: "user", content: "x" }]); // must not throw
});
