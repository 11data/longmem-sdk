# Google Drive → LongMem

Sync Google Drive into LongMem so your agents can search your documents. Native Google
Docs are exported to plain text and embedded; other files are indexed by name + link
(metadata keeps id, mime type, modified time, owners). Incremental on `modifiedTime`.

- **Self-contained** — a minimal `@dlt.resource` over the Drive v3 REST API (no `dlt init`).
- **Light** — `dlt` + `httpx` only. Mapping logic in `map.py` is pure and unit-tested.

## 1. Google setup

You need an OAuth2 access token with the **`drive.readonly`** scope. Any of these work:

- a **service account** with domain-wide delegation (best for unattended syncs), or
- the [OAuth 2.0 Playground](https://developers.google.com/oauthplayground) for a quick
  token, or
- `gcloud auth print-access-token` after `gcloud auth login --enable-gdrive-access`.

The recipe takes the token as-is and does not refresh it — wrap it in your own refresh
flow for long-running syncs.

## 2. Configure

```bash
export GDRIVE_TOKEN=ya29.xxx
export GDRIVE_QUERY="'<folderId>' in parents and trashed = false"   # optional
export LONGMEM_API_KEY=mv_xxx
export LONGMEM_COLLECTION=gdrive          # optional, default: gdrive
```

Omit `GDRIVE_QUERY` to sync everything the token can read (defaults to `trashed = false`).
See [Drive search query syntax](https://developers.google.com/drive/api/guides/search-files).

## 3. Install & run

```bash
pip install dlt httpx
pip install -e ../dlt-longmem
python pipeline.py
```

## Notes

- **Binary files (pdf, docx, pptx, …)** are indexed by name + link here. To extract their
  full text, download them and use LongMem's drop endpoint, which handles those formats.
- Licensing: [`dlt`](https://github.com/dlt-hub/dlt) is Apache-2.0.
