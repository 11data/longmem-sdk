"""Slack channel history -> LongMem, via a minimal self-contained dlt source.

Pulls ``conversations.history`` for a channel with cursor pagination and incremental
sync on the message ``ts``, then loads messages through the dlt-LongMem destination.

No `dlt init` needed: a standalone `@dlt.resource` over the Slack Web API.

Env:
    SLACK_TOKEN        bot token (xoxb-...) with channels:history + channels:read
    SLACK_CHANNEL_ID   the channel to sync (e.g. C0123456789)
    LONGMEM_API_KEY    your LongMem key
    LONGMEM_COLLECTION target collection (default: slack)

Run:  python -m pipeline      (from connectors/slack/)
"""

from __future__ import annotations

import os

import dlt
import httpx

from map import is_real_message, slack_message_to_row

SLACK_API = "https://slack.com/api"


@dlt.resource(name="slack_messages", write_disposition="merge", primary_key="ts")
def slack_messages(
    token: str = dlt.secrets.value,
    channel_id: str = dlt.config.value,
    oldest: dlt.sources.incremental = dlt.sources.incremental("ts", initial_value="0"),
):
    """Yield real messages from a channel newer than the last synced ts."""
    headers = {"Authorization": f"Bearer {token}"}
    cursor = None
    with httpx.Client(timeout=60) as http:
        while True:
            params = {"channel": channel_id, "limit": 200, "oldest": oldest.start_value}
            if cursor:
                params["cursor"] = cursor
            r = http.get(f"{SLACK_API}/conversations.history", headers=headers, params=params)
            r.raise_for_status()
            data = r.json()
            if not data.get("ok"):
                raise RuntimeError(f"Slack API error: {data.get('error')}")
            for msg in data.get("messages", []):
                if is_real_message(msg):
                    yield slack_message_to_row(msg, channel_id)
            cursor = (data.get("response_metadata") or {}).get("next_cursor")
            if not cursor:
                break


def main() -> None:
    from dlt_longmem import longmem
    channel = os.environ["SLACK_CHANNEL_ID"]
    pipeline = dlt.pipeline(pipeline_name="slack_to_longmem", destination=longmem(
        collection=os.getenv("LONGMEM_COLLECTION", "slack"),
        container_tag=channel,  # one channel = one sub-namespace
    ))
    info = pipeline.run(slack_messages(channel_id=channel))
    print(info)


if __name__ == "__main__":
    main()
