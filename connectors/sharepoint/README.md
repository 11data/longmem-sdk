# SharePoint → LongMem importer

Import an entire SharePoint / OneDrive document library into LongMem. Walks the library
via the Microsoft Graph API and streams every file into LongMem's async drop endpoint;
the worker extracts text (docx, pptx, xlsx, pdf, …), embeds it, and makes it searchable.

- **Resumable** — a state file records each item's `id`+`eTag`, so re-runs only import
  new or changed files.
- **Light** — stdlib + `httpx` only; official Graph REST API (no connector framework).
- **Bulk-safe** — uploads per file to the async queue, so one bad file can't sink the run.

## 1. One-time Azure setup (your tenant)

1. **Entra ID → App registrations → New registration.**
2. **API permissions → Microsoft Graph → Application permissions:** add
   `Sites.Read.All` and `Files.Read.All`, then **Grant admin consent**.
3. **Certificates & secrets → New client secret** (copy the value).
4. Note your **Directory (tenant) ID** and **Application (client) ID**.

> Application permissions = app-only access (no signed-in user). Scope it to specific
> sites with [Sites.Selected](https://learn.microsoft.com/graph/permissions-selected-overview)
> if you don't want tenant-wide read.

## 2. Run

```bash
pip install httpx

export GRAPH_TENANT_ID=...        # Directory (tenant) ID
export GRAPH_CLIENT_ID=...        # Application (client) ID
export GRAPH_CLIENT_SECRET=...    # client secret value
export SHAREPOINT_SITE="https://contoso.sharepoint.com/sites/Marketing"
export LONGMEM_API_KEY=mv_...     # LONGMEM_BASE_URL defaults to https://longmem.dev

python import_sharepoint.py --collection sharepoint --dry-run   # list what would import
python import_sharepoint.py --collection sharepoint             # do it
```

Options: `--collection`, `--max-file-mb` (default 10 — LongMem's per-file cap),
`--concurrency` (default 4), `--state <path>`, `--dry-run`.

## Notes

- **10 MB cap:** files larger than `--max-file-mb` are skipped and reported. LongMem's
  server cap is 10 MB; raise both if you need bigger files.
- **Cost:** prod embeds on-box (local ONNX), so bulk import has no per-file OpenAI cost —
  only worker processing time. Plain drop does not call the extraction LLM (that's
  `/remember` only), so a document import is cheap.
- **Re-runs are cheap:** unchanged files are skipped via the state file
  (`~/.longmem-sharepoint-state.json` by default).

## Alternatives (and licenses)

If you'd rather use a connector framework than this focused script:

| Tool | License | SharePoint support | Notes |
|---|---|---|---|
| **This script** | repo (MIT-spirit) | direct Graph | lightest; what we ship |
| **dlt** (dlthub) | Apache 2.0 | via its generic `rest_api` source against Graph, or `filesystem` for Azure Blob | great if you want incremental/state across *many* sources; no turnkey SharePoint tap |
| **Airbyte** | mostly MIT | dedicated "Microsoft SharePoint" source | most turnkey, but Docker-per-connector (heavy) |
| **n8n** | Sustainable Use License (**not** MIT) | prebuilt nodes | self-host internally OK; **cannot embed in a product** |

For a future multi-source connector platform, **dlt (Apache 2.0)** is the license-safe
foundation. **n8n is not** — it's fair-code, not OSI open source.
