"""Gmail -> LongMem, via a minimal self-contained dlt source.

Lists a mailbox (optionally filtered by a Gmail search query), fetches each message in
full, flattens it (see ``map.py``), and loads it through the dlt-LongMem destination —
emails become searchable agent memories. Incremental on ``internalDate``, so re-runs only
pull messages newer than the last sync.

No `dlt init` needed: a standalone `@dlt.resource` over the Gmail REST API.

Env:
    GMAIL_TOKEN         OAuth2 access token with the gmail.readonly scope
    GMAIL_QUERY         optional Gmail search, e.g. "in:inbox newer_than:1y" (default: in:inbox)
    LONGMEM_API_KEY     your LongMem key
    LONGMEM_COLLECTION  target collection (default: gmail)

Run:  python pipeline.py      (from connectors/gmail/)
"""

from __future__ import annotations

import os

import dlt
import httpx

from map import gmail_message_to_row

GMAIL_API = "https://gmail.googleapis.com/gmail/v1/users/me"


@dlt.resource(name="gmail_messages", write_disposition="merge", primary_key="message_id")
def gmail_messages(
    token: str = dlt.secrets.value,
    query: str = "in:inbox",
    since: dlt.sources.incremental = dlt.sources.incremental(
        "internal_date", initial_value="0"),
):
    """Yield flattened Gmail messages newer than the last synced internalDate."""
    headers = {"Authorization": f"Bearer {token}"}
    page_token = None
    with httpx.Client(timeout=60) as http:
        while True:
            params = {"q": query, "maxResults": 100}
            if page_token:
                params["pageToken"] = page_token
            r = http.get(f"{GMAIL_API}/messages", headers=headers, params=params)
            r.raise_for_status()
            data = r.json()
            for ref in data.get("messages", []):
                m = http.get(f"{GMAIL_API}/messages/{ref['id']}",
                             headers=headers, params={"format": "full"})
                m.raise_for_status()
                row = gmail_message_to_row(m.json())
                if row["internal_date"] and row["internal_date"] <= since.start_value:
                    continue
                if row["content"]:
                    yield row
            page_token = data.get("nextPageToken")
            if not page_token:
                break


def main() -> None:
    from dlt_longmem import longmem

    query = os.getenv("GMAIL_QUERY", "in:inbox")
    pipeline = dlt.pipeline(pipeline_name="gmail_to_longmem", destination=longmem(
        collection=os.getenv("LONGMEM_COLLECTION", "gmail"),
        container_tag=query,  # one query/mailbox view = one sub-namespace
    ))
    info = pipeline.run(gmail_messages(token=os.environ["GMAIL_TOKEN"], query=query))
    print(info)


if __name__ == "__main__":
    main()
