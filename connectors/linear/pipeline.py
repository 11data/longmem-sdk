"""Linear issues -> LongMem, via a minimal self-contained dlt source.

Queries the Linear GraphQL API for issues with cursor pagination and incremental sync on
``updatedAt``, flattens each issue (see ``map.py``), and loads it through the dlt-LongMem
destination — issues become searchable agent memories.

No `dlt init` needed: a standalone `@dlt.resource` over the Linear GraphQL API.

Env:
    LINEAR_API_KEY      personal API key (Settings -> API -> Personal API keys)
    LINEAR_TEAM_KEY     optional team key to scope to (e.g. ENG); default: all teams
    LONGMEM_API_KEY     your LongMem key
    LONGMEM_COLLECTION  target collection (default: linear)

Run:  python pipeline.py      (from connectors/linear/)
"""

from __future__ import annotations

import os

import dlt
import httpx

from map import linear_issue_to_row

LINEAR_API = "https://api.linear.app/graphql"

_QUERY = """
query Issues($after: String, $filter: IssueFilter) {
  issues(first: 100, after: $after, filter: $filter,
         orderBy: updatedAt) {
    pageInfo { hasNextPage endCursor }
    nodes {
      id identifier title description priorityLabel url updatedAt
      state { name } assignee { name } team { key }
      labels { nodes { name } }
    }
  }
}
"""


@dlt.resource(name="linear_issues", write_disposition="merge", primary_key="identifier")
def linear_issues(
    api_key: str = dlt.secrets.value,
    team_key: str | None = None,
    updated: dlt.sources.incremental = dlt.sources.incremental(
        "updatedAt", initial_value="1970-01-01T00:00:00.000Z"),
):
    """Yield flattened Linear issues updated since the last sync."""
    headers = {"Authorization": api_key, "Content-Type": "application/json"}
    # Scope to a team when asked; Linear's IssueFilter takes team { key { eq } }.
    flt = {"team": {"key": {"eq": team_key}}} if team_key else None
    cursor = None
    with httpx.Client(timeout=60) as http:
        while True:
            variables = {"after": cursor, "filter": flt}
            r = http.post(LINEAR_API, headers=headers,
                          json={"query": _QUERY, "variables": variables})
            r.raise_for_status()
            payload = r.json()
            if payload.get("errors"):
                raise RuntimeError(f"Linear API error: {payload['errors']}")
            conn = payload["data"]["issues"]
            for node in conn.get("nodes", []):
                row = linear_issue_to_row(node)
                if row["updatedAt"] and row["updatedAt"] <= updated.start_value:
                    continue
                if row["content"]:
                    yield row
            page = conn.get("pageInfo") or {}
            if not page.get("hasNextPage"):
                break
            cursor = page.get("endCursor")


def main() -> None:
    from dlt_longmem import longmem

    team_key = os.getenv("LINEAR_TEAM_KEY") or None
    pipeline = dlt.pipeline(pipeline_name="linear_to_longmem", destination=longmem(
        collection=os.getenv("LONGMEM_COLLECTION", "linear"),
        container_tag=team_key or "linear",  # one team = one sub-namespace
    ))
    info = pipeline.run(linear_issues(
        api_key=os.environ["LINEAR_API_KEY"], team_key=team_key))
    print(info)


if __name__ == "__main__":
    main()
