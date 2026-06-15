"""Pure Slack-message -> dlt-row mapping (stdlib only, unit-testable, no network)."""

from __future__ import annotations


def is_real_message(msg: dict) -> bool:
    """Skip join/leave/channel-event subtypes and empty messages."""
    if msg.get("type") != "message":
        return False
    if msg.get("subtype") in {"channel_join", "channel_leave", "channel_topic",
                              "channel_purpose", "channel_name", "bot_add", "bot_remove"}:
        return False
    return bool((msg.get("text") or "").strip())


def slack_message_to_row(msg: dict, channel_id: str, channel_name: str | None = None) -> dict:
    """Flatten a Slack message into a dlt row for the LongMem destination."""
    return {
        "content": (msg.get("text") or "").strip(),
        "channel_id": channel_id,
        "channel_name": channel_name,
        "user": msg.get("user") or msg.get("bot_id"),
        "ts": msg.get("ts"),
        "thread_ts": msg.get("thread_ts"),
        "reply_count": msg.get("reply_count", 0),
    }
