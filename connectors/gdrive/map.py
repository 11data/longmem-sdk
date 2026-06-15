"""Pure Google-Drive-file -> dlt-row mapping (stdlib only, unit-testable, no network).

We sync file *metadata* plus, for native Google Docs, their exported plain text (the
pipeline fetches the export; this module just shapes the row). Binary files (pdf, docx…)
are better imported through LongMem's drop endpoint, which extracts their text — the
README points there.
"""

from __future__ import annotations

GOOGLE_DOC = "application/vnd.google-apps.document"


def is_exportable_doc(file: dict) -> bool:
    """True for native Google Docs (exportable to text/plain)."""
    return file.get("mimeType") == GOOGLE_DOC


def gdrive_file_to_row(file: dict, text: str | None = None) -> dict:
    """Flatten a Drive file (+ optional exported text) into a dlt row."""
    name = file.get("name") or ""
    content = f"{name}\n\n{text}".strip() if text else name
    return {
        "content": content,
        "file_id": file.get("id"),
        "name": name,
        "mime_type": file.get("mimeType"),
        "web_view_link": file.get("webViewLink"),
        "modified_time": file.get("modifiedTime"),
        "owners": ", ".join(o.get("emailAddress", "") for o in file.get("owners") or []),
    }
