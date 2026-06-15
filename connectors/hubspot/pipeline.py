"""HubSpot CRM -> LongMem, via a minimal self-contained dlt source.

Pulls HubSpot CRM contacts with cursor pagination and incremental sync on
``lastmodifieddate``, flattens each contact (see ``map.py``), and loads it through the
dlt-LongMem destination — your CRM becomes searchable agent memory for sales/support bots.

No `dlt init` needed: a standalone `@dlt.resource` over the HubSpot CRM v3 REST API.

Env:
    HUBSPOT_TOKEN       private-app token (Settings -> Integrations -> Private Apps)
    HUBSPOT_OBJECT      CRM object to sync (default: contacts)
    LONGMEM_API_KEY     your LongMem key
    LONGMEM_COLLECTION  target collection (default: hubspot)

Run:  python pipeline.py      (from connectors/hubspot/)
"""

from __future__ import annotations

import os

import dlt
import httpx

from map import hubspot_contact_to_row

HUBSPOT_API = "https://api.hubapi.com/crm/v3/objects"
_PROPERTIES = ("firstname,lastname,email,company,jobtitle,phone,"
               "lifecyclestage,hs_lead_status,createdate,lastmodifieddate")


@dlt.resource(name="hubspot_contacts", write_disposition="merge", primary_key="contact_id")
def hubspot_contacts(
    token: str = dlt.secrets.value,
    hs_object: str = "contacts",
    updated: dlt.sources.incremental = dlt.sources.incremental(
        "updated_at", initial_value="1970-01-01T00:00:00.000Z"),
):
    """Yield flattened HubSpot records updated since the last sync."""
    headers = {"Authorization": f"Bearer {token}"}
    after = None
    with httpx.Client(timeout=60) as http:
        while True:
            params = {"limit": 100, "properties": _PROPERTIES}
            if after:
                params["after"] = after
            r = http.get(f"{HUBSPOT_API}/{hs_object}", headers=headers, params=params)
            r.raise_for_status()
            data = r.json()
            for obj in data.get("results", []):
                row = hubspot_contact_to_row(obj)
                if row["updated_at"] and row["updated_at"] <= updated.start_value:
                    continue
                if row["content"]:
                    yield row
            after = (((data.get("paging") or {}).get("next") or {}).get("after"))
            if not after:
                break


def main() -> None:
    from dlt_longmem import longmem

    hs_object = os.getenv("HUBSPOT_OBJECT", "contacts")
    pipeline = dlt.pipeline(pipeline_name="hubspot_to_longmem", destination=longmem(
        collection=os.getenv("LONGMEM_COLLECTION", "hubspot"),
        container_tag=f"hubspot-{hs_object}",  # one object type = one sub-namespace
    ))
    info = pipeline.run(hubspot_contacts(
        token=os.environ["HUBSPOT_TOKEN"], hs_object=hs_object))
    print(info)


if __name__ == "__main__":
    main()
