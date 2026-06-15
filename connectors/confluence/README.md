# Confluence → LongMem

Sync your Confluence Cloud pages into LongMem so your agents can search your wiki. Each
page becomes a memory: its title and body (storage-format XHTML, stripped to plain text)
are embedded; the space key, version, and URL are kept as metadata. Incremental — re-runs
only pull pages updated since the last sync.

- **Self-contained** — a minimal `@dlt.resource` over the Confluence Cloud REST API (no
  `dlt init`).
- **Light** — `dlt` + `httpx` only; the HTML→text stripper in `map.py` is pure stdlib
  (no bs4/lxml) and unit-tested.
- **Scoped** — the space key is used as the LongMem `container_tag`, so you can filter
  searches to one space.

## 1. Confluence setup

1. Create an **Atlassian API token**:
   <https://id.atlassian.com/manage-profile/security/api-tokens>.
2. Note your Confluence **base URL** (e.g. `https://yourorg.atlassian.net`) and, if you
   want to sync one space, its **space key** (e.g. `ENG`).

Auth is HTTP Basic with your account email as the username and the API token as the
password (Atlassian Cloud's standard scheme).

## 2. Configure

```bash
export CONFLUENCE_BASE_URL=https://yourorg.atlassian.net
export CONFLUENCE_EMAIL=you@yourorg.com
export CONFLUENCE_API_TOKEN=xxxxxxxx
export CONFLUENCE_SPACE_KEY=ENG          # optional; default: all spaces you can read
export LONGMEM_API_KEY=mv_xxx
export LONGMEM_COLLECTION=confluence     # optional, default: confluence
```

## 3. Install & run

```bash
pip install dlt httpx
pip install -e ../dlt-longmem            # the LongMem dlt destination
python pipeline.py
```

## Notes

- Incremental sync tracks the page **version timestamp** (`version.when`), so a re-run
  only fetches pages changed since the last run. Pages are keyed by id for merge.
- Bodies are **storage format** (XHTML); this recipe strips them to plain text. For rich
  page exports or attachments (PDF/Office), save the file and use LongMem's
  [drop endpoint](https://longmem.dev/docs/drop.html), which extracts and chunks them.
- Licensing: [`dlt`](https://github.com/dlt-hub/dlt) is Apache-2.0.
