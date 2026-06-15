# Slack → LongMem

Sync a Slack channel's history into LongMem so your agents can search past discussion.
Each real message becomes a memory (text embedded; channel, user, ts kept as metadata).
Incremental — re-runs only pull messages newer than the last synced `ts`.

- **Self-contained** — a minimal `@dlt.resource` over the Slack Web API (no `dlt init`).
- **Light** — `dlt` + `httpx` only. Mapping logic in `map.py` is pure and unit-tested.
- **Clean** — join/leave/topic system messages are filtered out.
- **Scoped** — the channel id is the LongMem `container_tag`, so searches can be filtered
  to one channel.

## 1. Slack setup

1. Create an app: <https://api.slack.com/apps> → **From scratch**.
2. **OAuth & Permissions → Bot Token Scopes:** add `channels:history` and
   `channels:read` (use `groups:history` for private channels).
3. **Install to workspace**, then copy the **Bot User OAuth Token** (`xoxb-...`).
4. Invite the bot to the channel: `/invite @yourbot`. Copy the channel id (`C…`) from the
   channel details.

## 2. Configure

```bash
export SLACK_TOKEN=xoxb-xxx
export SLACK_CHANNEL_ID=C0123456789
export LONGMEM_API_KEY=mv_xxx
export LONGMEM_COLLECTION=slack          # optional, default: slack
```

## 3. Install & run

```bash
pip install dlt httpx
pip install -e ../dlt-longmem
python pipeline.py
```

## Notes

- Threaded replies: this recipe reads top-level channel history. To include replies, add
  a `conversations.replies` pass keyed on `thread_ts` (the row already carries it).
- Licensing: [`dlt`](https://github.com/dlt-hub/dlt) is Apache-2.0.
