"""A dlt destination for LongMem — pipe any dlt source into agent memory.

    import dlt
    from dlt_longmem import longmem

    pipeline = dlt.pipeline(destination=longmem(collection="sharepoint"))
    pipeline.run(my_source())     # rows land in LongMem, searchable by your agents

Config: set `collection` (and optional `text_field`, `container_tag`, `base_url`) on the
factory call; provide the API key via the `LONGMEM_API_KEY` env var or dlt secrets.
Each record becomes a memory: its text column (or the whole row as JSON) is embedded,
the remaining columns are kept as metadata.
"""

import os

import dlt
import httpx

from dlt_longmem.sink import DEFAULT_BASE_URL, post_memories, record_to_memory

__all__ = ["longmem"]
__version__ = "0.2.0"


@dlt.destination(batch_size=100, loader_file_format="typed-jsonl", name="longmem")
def longmem(
    items,
    table,
    collection: str = dlt.config.value,
    api_key: str = None,
    base_url: str = DEFAULT_BASE_URL,
    text_field: str = None,
    container_tag: str = None,
) -> None:
    """dlt custom destination: write a batch of records to LongMem (bulk API)."""
    key = api_key or os.getenv("LONGMEM_API_KEY")
    if not key:
        raise ValueError("No LongMem API key: pass api_key= or set LONGMEM_API_KEY.")
    rows = list(items)
    if not rows:
        return
    memories = [record_to_memory(r, text_field, container_tag) for r in rows]
    with httpx.Client() as http:
        post_memories(http, base_url, key, collection, memories)
