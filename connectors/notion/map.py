"""Pure Notion-page -> dlt-row mapping (stdlib only, unit-testable, no network).

A Notion page object (from the API) is flattened into a row whose ``content`` field is
the page title plus its text-bearing properties. The dlt-LongMem destination then turns
``content`` into the memory text and keeps the rest as metadata.
"""

from __future__ import annotations


def _rich_text(parts: list | None) -> str:
    """Join a Notion rich_text array into plain text."""
    if not parts:
        return ""
    return "".join(p.get("plain_text", "") for p in parts if isinstance(p, dict))


def _prop_to_text(prop: dict) -> str:
    """Render one Notion property value to a short plain string (best-effort)."""
    t = prop.get("type")
    if t in ("title", "rich_text"):
        return _rich_text(prop.get(t))
    if t == "select":
        return (prop.get("select") or {}).get("name", "")
    if t == "multi_select":
        return ", ".join(o.get("name", "") for o in prop.get("multi_select") or [])
    if t == "people":
        return ", ".join(o.get("name", o.get("id", "")) for o in prop.get("people") or [])
    if t in ("date",):
        d = prop.get("date") or {}
        return d.get("start", "") + ((" → " + d["end"]) if d.get("end") else "")
    if t in ("number",):
        n = prop.get("number")
        return "" if n is None else str(n)
    if t in ("checkbox",):
        return "yes" if prop.get("checkbox") else "no"
    if t in ("url", "email", "phone_number"):
        return prop.get(t) or ""
    return ""


def page_title(page: dict) -> str:
    """Extract the page title from whichever property holds the title."""
    for prop in (page.get("properties") or {}).values():
        if isinstance(prop, dict) and prop.get("type") == "title":
            return _rich_text(prop.get("title"))
    return ""


def notion_page_to_row(page: dict) -> dict:
    """Flatten a Notion page into a dlt row for the LongMem destination."""
    props = page.get("properties") or {}
    title = page_title(page)
    lines = [title] if title else []
    for name, prop in props.items():
        if not isinstance(prop, dict) or prop.get("type") == "title":
            continue
        val = _prop_to_text(prop)
        if val:
            lines.append(f"{name}: {val}")
    return {
        "content": "\n".join(lines).strip(),
        "page_id": page.get("id"),
        "url": page.get("url"),
        "created_time": page.get("created_time"),
        "last_edited_time": page.get("last_edited_time"),
    }
