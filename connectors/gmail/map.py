"""Pure Gmail-message -> dlt-row mapping (stdlib only, unit-testable, no network).

A Gmail API message resource (``users.messages.get``, format=full) is flattened into a
row whose ``content`` is the subject + sender + the plain-text body (falling back to the
API ``snippet`` when no text part is present). The dlt-LongMem destination embeds
``content`` and keeps the ids, participants, and date as metadata.
"""

from __future__ import annotations

import base64


def _b64url(data: str | None) -> str:
    """Decode a Gmail base64url body part to text (padding-tolerant, lossy on bad bytes)."""
    if not data:
        return ""
    pad = "=" * (-len(data) % 4)
    try:
        return base64.urlsafe_b64decode(data + pad).decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 — a malformed part shouldn't sink the whole sync
        return ""


def header(msg: dict, name: str) -> str:
    """Case-insensitive lookup of a header value from a Gmail message payload."""
    name = name.lower()
    for h in ((msg.get("payload") or {}).get("headers") or []):
        if (h.get("name") or "").lower() == name:
            return h.get("value") or ""
    return ""


def _walk_parts(part: dict):
    """Yield this payload part and all nested parts, depth-first."""
    yield part
    for child in part.get("parts") or []:
        yield from _walk_parts(child)


def message_body(msg: dict) -> str:
    """Best-effort plain-text body: prefer text/plain, else strip nothing and use snippet."""
    payload = msg.get("payload") or {}
    for part in _walk_parts(payload):
        if part.get("mimeType") == "text/plain":
            txt = _b64url((part.get("body") or {}).get("data"))
            if txt.strip():
                return txt.strip()
    # single-part messages carry the body directly on the payload
    if payload.get("mimeType", "").startswith("text/"):
        txt = _b64url((payload.get("body") or {}).get("data"))
        if txt.strip():
            return txt.strip()
    return (msg.get("snippet") or "").strip()


def gmail_message_to_row(msg: dict) -> dict:
    """Flatten a Gmail message into a dlt row for the LongMem destination."""
    subject = header(msg, "Subject")
    sender = header(msg, "From")
    to = header(msg, "To")
    date = header(msg, "Date")
    body = message_body(msg)

    lines = []
    if subject:
        lines.append(f"Subject: {subject}")
    if sender:
        lines.append(f"From: {sender}")
    if to:
        lines.append(f"To: {to}")
    if body:
        lines.append("")
        lines.append(body)

    return {
        "content": "\n".join(lines).strip(),
        "message_id": msg.get("id"),
        "thread_id": msg.get("threadId"),
        "subject": subject or None,
        "sender": sender or None,
        "date": date or None,
        "internal_date": msg.get("internalDate"),
        "label_ids": ",".join(msg.get("labelIds") or []) or None,
    }
