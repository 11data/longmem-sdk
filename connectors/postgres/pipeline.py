"""Postgres table -> LongMem, via a minimal self-contained dlt source.

Streams rows from one Postgres table with a server-side cursor and incremental sync on a
monotonic column (``updated_at`` by default, or a numeric ``id``), flattens each row (see
``map.py``), and loads them through the dlt-LongMem destination — rows become searchable
agent memories. Re-runs only pull rows whose cursor advanced since the last sync.

No `dlt init`, no SQLAlchemy: a standalone `@dlt.resource` over psycopg (v3).

Env:
    PG_DSN              postgres DSN, e.g. postgresql://user:pass@host:5432/db
    PG_TABLE            table to sync, e.g. public.customers
    PG_TEXT_COLUMNS     comma-separated columns to embed, e.g. "name,notes"
    PG_ID_COLUMN        primary-key column (default: id)
    PG_CURSOR_COLUMN    monotonic incremental column (default: updated_at)
    LONGMEM_API_KEY     your LongMem key
    LONGMEM_COLLECTION  target collection (default: postgres)

Run:  python pipeline.py      (from connectors/postgres/)
"""

from __future__ import annotations

import os
import re

import dlt
import psycopg

from map import row_to_memory

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)?$")


def _ident(name: str) -> str:
    """Whitelist a (optionally schema-qualified) SQL identifier — no quoting tricks."""
    if not _IDENT_RE.match(name or ""):
        raise ValueError(f"unsafe SQL identifier: {name!r}")
    return name


@dlt.resource(name="pg_rows", write_disposition="merge")
def pg_rows(
    dsn: str = dlt.secrets.value,
    table: str = dlt.config.value,
    text_columns: list | None = None,
    id_column: str = "id",
    cursor_column: str = "updated_at",
):
    """Yield rows newer than the last sync as flattened LongMem memories."""
    tbl, curc = _ident(table), _ident(cursor_column)
    _ident(id_column)  # validate; used by the destination as primary key
    state = dlt.current.resource_state().setdefault("incremental", {})
    last = state.get("last_value")

    where, params = "", []
    if last is not None:
        where = f"WHERE {curc} > %s"
        params = [last]
    sql = f"SELECT * FROM {tbl} {where} ORDER BY {curc} ASC"  # noqa: S608 — identifiers whitelisted

    high = last
    with psycopg.connect(dsn) as conn:
        with conn.cursor(name="longmem_stream") as cur:  # server-side cursor = streaming
            cur.itersize = 1000
            cur.execute(sql, params)
            cols = [d.name for d in cur.description]
            for rec in cur:
                row = dict(zip(cols, rec))
                mem = row_to_memory(row, text_columns or [], id_column=id_column, table=table)
                if not mem["content"]:
                    continue
                yield mem
                cval = row.get(cursor_column)
                if cval is not None and (high is None or cval > high):
                    high = cval
    state["last_value"] = high


def main() -> None:
    from dlt_longmem import longmem

    table = os.environ["PG_TABLE"]
    text_columns = [c.strip() for c in os.getenv("PG_TEXT_COLUMNS", "").split(",") if c.strip()]
    id_column = os.getenv("PG_ID_COLUMN", "id")
    cursor_column = os.getenv("PG_CURSOR_COLUMN", "updated_at")

    pipeline = dlt.pipeline(pipeline_name="postgres_to_longmem", destination=longmem(
        collection=os.getenv("LONGMEM_COLLECTION", "postgres"),
        container_tag=table,  # one table = one sub-namespace you can filter searches to
    ))
    resource = pg_rows(
        dsn=os.environ["PG_DSN"], table=table, text_columns=text_columns,
        id_column=id_column, cursor_column=cursor_column,
    ).apply_hints(primary_key=id_column)
    info = pipeline.run(resource)
    print(info)


if __name__ == "__main__":
    main()
