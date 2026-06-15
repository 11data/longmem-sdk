"""Pure Confluence-page -> dlt-row mapping (stdlib only, unit-testable, no network).

A Confluence Cloud content node (from the REST API) is flattened into a row whose
``content`` is the page title plus its body rendered to plain text. Confluence stores
bodies in "storage format" (XHTML); we strip tags and unescape entities with a tiny
stdlib-only helper (no bs4/lxml). The dlt-LongMem destination embeds ``content`` and keeps
the space, version, and URL as metadata.
"""

from __future__ import annotations

import html
import re

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"[ \t\r\f\v]+")
_BLANKS_RE = re.compile(r"\n\s*\n\s*\n+")


def html_to_text(value: str | None) -> str:
    """Strip XHTML/HTML tags to plain text (stdlib only): block tags -> newlines, then
    drop remaining tags, unescape entities, and collapse whitespace."""
    if not value:
        return ""
    # turn common block boundaries into newlines so text doesn't run together
    s = re.sub(r"(?i)<\s*/?\s*(p|div|br|li|h[1-6]|tr|table|ul|ol|blockquote)[^>]*>", "\n", value)
    s = _TAG_RE.sub("", s)            # drop any remaining tags
    s = html.unescape(s)             # &amp; &lt; &nbsp; ...
    s = s.replace("\xa0", " ")
    s = _WS_RE.sub(" ", s)
    s = "\n".join(line.strip() for line in s.split("\n"))
    s = _BLANKS_RE.sub("\n\n", s)
    return s.strip()


def _page_url(page: dict) -> str | None:
    links = page.get("_links") or {}
    webui = links.get("webui")
    base = links.get("base")
    if webui and base:
        return base.rstrip("/") + webui
    return webui or base or None


def confluence_page_to_row(page: dict) -> dict:
    """Flatten a Confluence content node into a dlt row for the LongMem destination."""
    title = (page.get("title") or "").strip()
    storage = (((page.get("body") or {}).get("storage")) or {}).get("value")
    body = html_to_text(storage)
    space = ((page.get("space") or {}).get("key") or "").strip()
    version = (page.get("version") or {}).get("number")
    when = (page.get("version") or {}).get("when")

    lines = []
    if title:
        lines.append(title)
    if body:
        lines.append("")
        lines.append(body)

    return {
        "content": "\n".join(lines).strip(),
        "page_id": page.get("id"),
        "type": page.get("type"),
        "space": space or None,
        "version": version,
        "updated_at": when,
        "url": _page_url(page),
    }
