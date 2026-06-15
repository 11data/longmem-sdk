"""Pure Postgres-row -> dlt-row mapping (stdlib only, unit-testable, no DB).

A database row (a ``dict`` of column -> value) is flattened into a row whose ``content``
field is the chosen text columns rendered as ``col: value`` lines. The dlt-LongMem
destination embeds ``content`` and keeps every other key as metadata, so the row's id,
its source table, and the non-text columns stay queryable/filterable.

``content`` and ``table`` are reserved output keys — a source column with either name is
dropped from metadata (its value would otherwise be clobbered).
"""

from __future__ import annotations

_RESERVED = ("content", "table")


def _render(value) -> str:
    """Render a column value to a short plain string (best-effort, stdlib only)."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def row_to_memory(row: dict, text_columns, id_column: str = "id", table: str = "rows") -> dict:
    """Flatten a DB row into a dlt row for the LongMem destination.

    - ``content`` = the ``text_columns`` rendered as ``col: value`` lines, empty values
      skipped. If none are given (or all are empty), every non-id column is used so a row
      is never silently dropped.
    - the id value (under ``id_column``), the source ``table``, and the remaining columns
      are kept so the destination stores them as metadata.
    """
    text_cols = list(text_columns or [])
    lines = []
    for col in text_cols:
        val = _render(row.get(col)).strip()
        if val:
            lines.append(f"{col}: {val}")
    if not lines:
        # nothing chosen/usable -> fall back to every non-id column
        for col, val in row.items():
            if col == id_column:
                continue
            rendered = _render(val).strip()
            if rendered:
                lines.append(f"{col}: {rendered}")

    out = {"content": "\n".join(lines), "table": table}
    if id_column in row:
        out[id_column] = row[id_column]
    # keep non-text columns as metadata (text columns are already inside `content`)
    for col, val in row.items():
        if col in text_cols or col == id_column or col in _RESERVED:
            continue
        out[col] = val
    return out
