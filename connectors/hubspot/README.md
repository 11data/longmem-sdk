# HubSpot → LongMem

Sync your HubSpot CRM contacts into LongMem so your sales/support agents can search them.
Each contact becomes a memory: its name and key properties (title, company, email, phone,
lifecycle stage, lead status) are embedded; the contact id, email, company, and update
time are kept as metadata. Incremental — re-runs only pull contacts modified since the
last sync.

- **Self-contained** — a minimal `@dlt.resource` over the HubSpot CRM v3 REST API (no
  `dlt init`).
- **Light** — `dlt` + `httpx` only. Mapping logic in `map.py` is pure and unit-tested.
- **Scoped** — the object type is used as the LongMem `container_tag`
  (`hubspot-contacts`), so you can filter searches to it.

## 1. HubSpot setup

1. In HubSpot, go to **Settings → Integrations → Private Apps** and create a private app.
2. Give it the **`crm.objects.contacts.read`** scope and copy the access token.

## 2. Configure

```bash
export HUBSPOT_TOKEN=pat-xxxxxxxx
export HUBSPOT_OBJECT=contacts            # optional, default: contacts
export LONGMEM_API_KEY=mv_xxx
export LONGMEM_COLLECTION=hubspot         # optional, default: hubspot
```

## 3. Install & run

```bash
pip install dlt httpx
pip install -e ../dlt-longmem            # the LongMem dlt destination
python pipeline.py
```

## Notes

- Incremental sync tracks `lastmodifieddate`, so a re-run only fetches contacts changed
  since the last run. Contacts are keyed by their HubSpot id for merge.
- This recipe syncs **contacts**; other CRM objects (companies, deals, tickets) are
  analogous — point `HUBSPOT_OBJECT` at them and adjust the properties/mapping.
- Licensing: [`dlt`](https://github.com/dlt-hub/dlt) is Apache-2.0.
