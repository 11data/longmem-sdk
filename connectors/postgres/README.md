# Postgres → LongMem

Sync any Postgres table into LongMem so your agents can search it. Each row becomes a
memory: the columns you pick are embedded as `col: value` text; the row id, the source
table, and the remaining columns are kept as metadata. Incremental — re-runs only pull
rows whose cursor column advanced since the last sync.

- **Self-contained** — a minimal `@dlt.resource` over psycopg (no `dlt init`, no ORM).
- **Streaming** — a server-side cursor, so a large table never loads into memory at once.
- **Scoped** — the table name is used as the LongMem `container_tag`, so you can filter
  searches to one table.
- **Pure mapping** — `row_to_memory` in `map.py` is stdlib-only and unit-tested.

## 1. Configure

```bash
export PG_DSN="postgresql://user:pass@host:5432/db"
export PG_TABLE="public.customers"
export PG_TEXT_COLUMNS="name,notes"     # columns to embed (comma-separated)
export PG_ID_COLUMN="id"                 # primary key (default: id)
export PG_CURSOR_COLUMN="updated_at"     # monotonic incremental column (default: updated_at)
export LONGMEM_API_KEY="mv_xxx"
export LONGMEM_COLLECTION="postgres"     # optional, default: postgres
```

The cursor column must be monotonic (a timestamp like `updated_at`, or an ever-increasing
`id`). On each run only rows with `cursor > last_seen` are fetched; the high-water mark is
persisted in dlt's pipeline state. If you leave `PG_TEXT_COLUMNS` empty, every non-id
column is embedded.

Note: `content` and `table` are reserved output keys — a source column with either name is
dropped from metadata to avoid clobbering. Rename such a column in a DB view if you need it.

## 2. Install & run

```bash
pip install dlt psycopg                  # psycopg v3
pip install -e ../dlt-longmem            # the LongMem dlt destination
python pipeline.py
```

## Notes

- **Identifiers are whitelisted** (`schema.table` / column names must match
  `^[A-Za-z_][A-Za-z0-9_]*$`); values are always passed as bound parameters, so this is
  not vulnerable to SQL injection. It does not support quoted/mixed-case identifiers — use
  a view if your table needs them.
- For a one-shot full load, point `PG_CURSOR_COLUMN` at the primary key and delete the
  pipeline state to re-import.
- Licensing: [`dlt`](https://github.com/dlt-hub/dlt) is Apache-2.0;
  [`psycopg`](https://www.psycopg.org/) is LGPL-3.0.
