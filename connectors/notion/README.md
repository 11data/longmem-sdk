# Notion → LongMem

Sync a Notion database into LongMem so your agents can search it. Each page becomes a
memory: its title and text-bearing properties are embedded; ids, URL, and timestamps are
kept as metadata. Incremental — re-runs only pull pages edited since the last sync.

- **Self-contained** — a minimal `@dlt.resource` over the Notion REST API (no `dlt init`).
- **Light** — `dlt` + `httpx` only. Mapping logic in `map.py` is pure and unit-tested.
- **Scoped** — the Notion database id is used as the LongMem `container_tag`, so you can
  filter searches to one database.

## 1. Notion setup

1. Create an **internal integration**: <https://www.notion.so/my-integrations> → copy the
   token (`secret_...`).
2. Open the database in Notion → **⋯ → Connections → add your integration** (this grants
   it read access).
3. Copy the **database id** from the database URL (the 32-char hex before `?v=`).

## 2. Configure

```bash
export NOTION_TOKEN=secret_xxx
export NOTION_DATABASE_ID=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
export LONGMEM_API_KEY=mv_xxx
export LONGMEM_COLLECTION=notion        # optional, default: notion
```

dlt also reads `NOTION_TOKEN` from `.dlt/secrets.toml` if you prefer; never commit secrets.

## 3. Install & run

```bash
pip install dlt httpx
pip install -e ../dlt-longmem          # the LongMem dlt destination
python pipeline.py
```

## Notes

- Page **body blocks** are not fetched in this recipe (it syncs page title + properties,
  which is enough for most databases). To ingest full long-form page content, export the
  page and use LongMem's drop endpoint, which chunks and extracts text.
- Licensing: [`dlt`](https://github.com/dlt-hub/dlt) is Apache-2.0.
