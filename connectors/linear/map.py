"""Pure Linear-issue -> dlt-row mapping (stdlib only, unit-testable, no network).

A Linear issue (a GraphQL node from the API) is flattened into a row whose ``content`` is
the issue title plus its description and a few human-readable fields. The dlt-LongMem
destination embeds ``content`` and keeps the identifier, url, state, assignee, team, and
update time as metadata.
"""

from __future__ import annotations


def _labels(issue: dict) -> str:
    """Join Linear label names (labels { nodes { name } }) into a comma list."""
    nodes = ((issue.get("labels") or {}).get("nodes")) or []
    return ", ".join(n.get("name", "") for n in nodes if isinstance(n, dict) and n.get("name"))


def linear_issue_to_row(issue: dict) -> dict:
    """Flatten a Linear issue into a dlt row for the LongMem destination."""
    title = (issue.get("title") or "").strip()
    description = (issue.get("description") or "").strip()
    state = ((issue.get("state") or {}).get("name") or "").strip()
    assignee = ((issue.get("assignee") or {}).get("name") or "").strip()
    team = ((issue.get("team") or {}).get("key") or "").strip()
    priority = (issue.get("priorityLabel") or "").strip()
    labels = _labels(issue)

    lines = []
    if title:
        lines.append(title)
    if description:
        lines.append("")
        lines.append(description)
    fields = [("State", state), ("Assignee", assignee), ("Priority", priority),
              ("Labels", labels)]
    extra = [f"{k}: {v}" for k, v in fields if v]
    if extra:
        lines.append("")
        lines.extend(extra)

    return {
        "content": "\n".join(lines).strip(),
        "identifier": issue.get("identifier"),
        "url": issue.get("url"),
        "state": state or None,
        "assignee": assignee or None,
        "team": team or None,
        "priority": priority or None,
        "updatedAt": issue.get("updatedAt"),
    }
