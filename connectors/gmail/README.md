# Gmail → LongMem

Sync a Gmail mailbox into LongMem so your agents can search your email. Each message
becomes a memory: its subject, sender, and plain-text body are embedded; ids,
participants, and date are kept as metadata. Incremental — re-runs only pull messages
received since the last sync.

- **Self-contained** — a minimal `@dlt.resource` over the Gmail REST API (no `dlt init`).
- **Light** — `dlt` + `httpx` only. Mapping logic in `map.py` is pure and unit-tested
  (including base64url body decoding).
- **Scoped** — the Gmail search query is used as the LongMem `container_tag`, so you can
  filter searches to one mailbox view.

## 1. Gmail setup

1. In Google Cloud, enable the **Gmail API** and create an OAuth client.
2. Obtain an **access token** with the `https://www.googleapis.com/auth/gmail.readonly`
   scope (e.g. via the OAuth playground for a quick test, or your own refresh flow).
3. Tokens are short-lived — for ongoing syncs, mint a fresh access token from a stored
   refresh token before each run.

## 2. Configure

```bash
export GMAIL_TOKEN="ya29.xxx"                  # OAuth2 access token (gmail.readonly)
export GMAIL_QUERY="in:inbox newer_than:1y"    # optional, default: in:inbox
export LONGMEM_API_KEY="mv_xxx"
export LONGMEM_COLLECTION="gmail"              # optional, default: gmail
```

The query uses [Gmail search operators](https://support.google.com/mail/answer/7190)
(`from:`, `label:`, `newer_than:`, …). Incremental sync tracks `internalDate`, so a
re-run only fetches messages newer than the last one seen.

## 3. Install & run

```bash
pip install dlt httpx
pip install -e ../dlt-longmem            # the LongMem dlt destination
python pipeline.py
```

## Notes

- The recipe embeds the **plain-text** body (falling back to the API `snippet` when a
  message has no text part). HTML-only bodies are not stripped to text here — narrow with
  `GMAIL_QUERY` or pre-filter if that matters for your mailbox.
- Attachments are not fetched. For attachment contents, save them and use LongMem's file
  [drop endpoint](https://longmem.dev/docs/drop.html), which extracts and chunks them.
- Licensing: [`dlt`](https://github.com/dlt-hub/dlt) is Apache-2.0.
