# Linear → LongMem

Sync your Linear issues into LongMem so your agents can search them. Each issue becomes a
memory: its title, description, and key fields (state, assignee, priority, labels) are
embedded; the identifier, URL, team, and update time are kept as metadata. Incremental —
re-runs only pull issues updated since the last sync.

- **Self-contained** — a minimal `@dlt.resource` over the Linear GraphQL API (no `dlt init`).
- **Light** — `dlt` + `httpx` only. Mapping logic in `map.py` is pure and unit-tested.
- **Scoped** — the team key is used as the LongMem `container_tag`, so you can filter
  searches to one team.

## 1. Linear setup

1. In Linear, open **Settings → API → Personal API keys** and create a key.
2. (Optional) note the **team key** (the short prefix in issue ids, e.g. `ENG` in
   `ENG-123`) if you want to sync a single team.

## 2. Configure

```bash
export LINEAR_API_KEY=lin_api_xxx
export LINEAR_TEAM_KEY=ENG               # optional; default: all teams
export LONGMEM_API_KEY=mv_xxx
export LONGMEM_COLLECTION=linear         # optional, default: linear
```

The Linear personal API key is sent in the `Authorization` header directly (no `Bearer`
prefix), as Linear's API expects. Never commit secrets.

## 3. Install & run

```bash
pip install dlt httpx
pip install -e ../dlt-longmem            # the LongMem dlt destination
python pipeline.py
```

## Notes

- Incremental sync tracks `updatedAt`, so a re-run only fetches issues changed since the
  last run. Issues are keyed by their human identifier (e.g. `ENG-123`) for merge.
- Comments and attachments are not fetched in this recipe (it syncs the issue title,
  description, and fields, which is enough for most search). 
- Licensing: [`dlt`](https://github.com/dlt-hub/dlt) is Apache-2.0.
