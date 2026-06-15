"""Google Drive -> LongMem, via a minimal self-contained dlt source.

Lists Drive files with pagination and incremental sync on ``modifiedTime``; for native
Google Docs it exports plain text, then loads each file through the dlt-LongMem
destination. Binary files (pdf/docx/…) are listed by name+link — import those through
LongMem's drop endpoint for full text extraction.

No `dlt init` needed: a standalone `@dlt.resource` over the Drive v3 REST API.

Auth: an OAuth2 access token with the ``drive.readonly`` scope (refresh it however you
prefer — service account, gcloud, or the OAuth playground). Pass it as GDRIVE_TOKEN.

Env:
    GDRIVE_TOKEN        OAuth2 access token (drive.readonly)
    GDRIVE_QUERY        optional Drive query, e.g. "'<folderId>' in parents"
    LONGMEM_API_KEY     your LongMem key
    LONGMEM_COLLECTION  target collection (default: gdrive)

Run:  python -m pipeline      (from connectors/gdrive/)
"""

from __future__ import annotations

import os

import dlt
import httpx

from map import gdrive_file_to_row, is_exportable_doc

DRIVE_API = "https://www.googleapis.com/drive/v3"
FIELDS = "nextPageToken,files(id,name,mimeType,webViewLink,modifiedTime,owners(emailAddress))"


def _export_text(http: httpx.Client, token: str, file_id: str) -> str | None:
    try:
        r = http.get(f"{DRIVE_API}/files/{file_id}/export",
                     headers={"Authorization": f"Bearer {token}"},
                     params={"mimeType": "text/plain"})
        if r.status_code == 200:
            return r.text
    except Exception:  # noqa: BLE001 — export is best-effort; fall back to name only
        pass
    return None


@dlt.resource(name="gdrive_files", write_disposition="merge", primary_key="file_id")
def gdrive_files(
    token: str = dlt.secrets.value,
    query: str = dlt.config.value,
    modified: dlt.sources.incremental = dlt.sources.incremental(
        "modified_time", initial_value="1970-01-01T00:00:00.000Z"),
):
    """Yield Drive files (newest first) modified since the last sync."""
    headers = {"Authorization": f"Bearer {token}"}
    page_token = None
    with httpx.Client(timeout=60) as http:
        while True:
            params = {"fields": FIELDS, "pageSize": 100, "orderBy": "modifiedTime",
                      "q": query or "trashed = false"}
            if page_token:
                params["pageToken"] = page_token
            r = http.get(f"{DRIVE_API}/files", headers=headers, params=params)
            r.raise_for_status()
            data = r.json()
            for f in data.get("files", []):
                if f.get("modifiedTime", "") <= modified.start_value:
                    continue
                text = _export_text(http, token, f["id"]) if is_exportable_doc(f) else None
                yield gdrive_file_to_row(f, text)
            page_token = data.get("nextPageToken")
            if not page_token:
                break


def main() -> None:
    from dlt_longmem import longmem
    pipeline = dlt.pipeline(pipeline_name="gdrive_to_longmem", destination=longmem(
        collection=os.getenv("LONGMEM_COLLECTION", "gdrive"),
    ))
    info = pipeline.run(gdrive_files(query=os.getenv("GDRIVE_QUERY", "")))
    print(info)


if __name__ == "__main__":
    main()
