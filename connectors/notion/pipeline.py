"""Notion database -> LongMem, via a minimal self-contained dlt source.

Queries a Notion database with cursor pagination and incremental sync on
``last_edited_time``, flattens each page (see ``map.py``), and loads it through the
dlt-LongMem destination — pages become searchable agent memories.

No `dlt init` needed: this is a standalone `@dlt.resource` over the Notion REST API.

Env:
    NOTION_TOKEN        integration token (secret_...)
    NOTION_DATABASE_ID  the database to sync
    LONGMEM_API_KEY     your LongMem key
    LONGMEM_COLLECTION  target collection (default: notion)

Run:  python -m pipeline      (from connectors/notion/)
"""

from __future__ import annotations

import os

import dlt
import httpx
from dlt.sources.helpers import requests  # noqa: F401  (kept for parity; we use httpx)

from map import notion_page_to_row

NOTION_API = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"


@dlt.resource(name="notion_pages", write_disposition="merge", primary_key="page_id")
def notion_pages(
    token: str = dlt.secrets.value,
    database_id: str = dlt.config.value,
    last_edited: dlt.sources.incremental = dlt.sources.incremental(
        "last_edited_time", initial_value="1970-01-01T00:00:00.000Z"),
):
    """Yield flattened Notion pages newer than the last sync."""
    headers = {"Authorization": f"Bearer {token}", "Notion-Version": NOTION_VERSION,
               "Content-Type": "application/json"}
    cursor = None
    with httpx.Client(timeout=60) as http:
        while True:
            body: dict = {"page_size": 100,
                          "sorts": [{"timestamp": "last_edited_time", "direction": "ascending"}]}
            if cursor:
                body["start_cursor"] = cursor
            r = http.post(f"{NOTION_API}/databases/{database_id}/query", headers=headers, json=body)
            r.raise_for_status()
            data = r.json()
            for page in data.get("results", []):
                row = notion_page_to_row(page)
                if row["last_edited_time"] and row["last_edited_time"] <= last_edited.start_value:
                    continue
                if row["content"]:
                    yield row
            if not data.get("has_more"):
                break
            cursor = data.get("next_cursor")


def main() -> None:
    from dlt_longmem import longmem
    db_id = os.environ["NOTION_DATABASE_ID"]
    pipeline = dlt.pipeline(pipeline_name="notion_to_longmem", destination=longmem(
        collection=os.getenv("LONGMEM_COLLECTION", "notion"),
        container_tag=db_id,  # one Notion database = one sub-namespace
    ))
    info = pipeline.run(notion_pages(database_id=db_id))
    print(info)


if __name__ == "__main__":
    main()
