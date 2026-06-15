"""Confluence Cloud -> LongMem, via a minimal self-contained dlt source.

Lists Confluence content with offset pagination and incremental sync on the page version
timestamp, strips each page's storage-format body to text (see ``map.py``), and loads it
through the dlt-LongMem destination — wiki pages become searchable agent memories.

No `dlt init` needed: a standalone `@dlt.resource` over the Confluence Cloud REST API.

Env:
    CONFLUENCE_BASE_URL   e.g. https://yourorg.atlassian.net
    CONFLUENCE_EMAIL      your Atlassian account email
    CONFLUENCE_API_TOKEN  an Atlassian API token
    CONFLUENCE_SPACE_KEY  optional space key to scope to (e.g. ENG)
    LONGMEM_API_KEY       your LongMem key
    LONGMEM_COLLECTION    target collection (default: confluence)

Run:  python pipeline.py      (from connectors/confluence/)
"""

from __future__ import annotations

import os

import dlt
import httpx

from map import confluence_page_to_row

_PAGE_LIMIT = 50


@dlt.resource(name="confluence_pages", write_disposition="merge", primary_key="page_id")
def confluence_pages(
    base_url: str = dlt.config.value,
    email: str = dlt.secrets.value,
    api_token: str = dlt.secrets.value,
    space_key: str | None = None,
    updated: dlt.sources.incremental = dlt.sources.incremental(
        "updated_at", initial_value="1970-01-01T00:00:00.000Z"),
):
    """Yield flattened Confluence pages updated since the last sync."""
    api = base_url.rstrip("/") + "/wiki/rest/api/content"
    params = {"expand": "body.storage,version,space", "limit": _PAGE_LIMIT, "start": 0}
    if space_key:
        params["spaceKey"] = space_key
    with httpx.Client(timeout=60, auth=(email, api_token)) as http:
        while True:
            r = http.get(api, params=params)
            r.raise_for_status()
            data = r.json()
            results = data.get("results", [])
            for node in results:
                row = confluence_page_to_row(node)
                if row["updated_at"] and row["updated_at"] <= updated.start_value:
                    continue
                if row["content"]:
                    yield row
            # offset pagination: stop when the last page returned fewer than the limit
            if len(results) < _PAGE_LIMIT:
                break
            params["start"] += _PAGE_LIMIT


def main() -> None:
    from dlt_longmem import longmem

    space_key = os.getenv("CONFLUENCE_SPACE_KEY") or None
    pipeline = dlt.pipeline(pipeline_name="confluence_to_longmem", destination=longmem(
        collection=os.getenv("LONGMEM_COLLECTION", "confluence"),
        container_tag=space_key or "confluence",  # one space = one sub-namespace
    ))
    info = pipeline.run(confluence_pages(
        base_url=os.environ["CONFLUENCE_BASE_URL"],
        email=os.environ["CONFLUENCE_EMAIL"],
        api_token=os.environ["CONFLUENCE_API_TOKEN"],
        space_key=space_key,
    ))
    print(info)


if __name__ == "__main__":
    main()
