# dlt-longmem — a dlt destination for LongMem

Pipe **any** [dlt](https://dlthub.com) source into LongMem, so your agents can search it.
dlt already connects to SharePoint (via its `rest_api`/`filesystem` sources), Notion,
Postgres, Salesforce, Slack, Google Drive, S3, and dozens more — this destination lands
all of it in agent memory with one command.

```python
import dlt
from dlt_longmem import longmem

pipeline = dlt.pipeline(pipeline_name="kb", destination=longmem(collection="docs"))
pipeline.run(my_source())          # rows → LongMem, embedded + searchable
```

## Install

```
pip install dlt-longmem            # (publishing pending; until then install from source)
pip install "git+https://github.com/11data/longmem-sdk#subdirectory=connectors/dlt-longmem"
```

## Configure

- **API key:** set `LONGMEM_API_KEY=mv_...` (or pass `api_key=` / use dlt secrets).
- **collection:** required — which LongMem collection to write to.
- **text_field** (optional): which column holds the memory body. If omitted, the
  destination uses the first of `content/text/body/summary/description/title`, else the
  whole row serialized as JSON. The remaining columns are stored as searchable `metadata`.
- **container_tag** (optional): a sub-namespace within the collection.
- **base_url** (optional): defaults to `https://longmem.dev`.

```python
longmem(collection="tickets", text_field="description", container_tag="acme")
```

## How it maps

Each record → one LongMem memory: the text column is embedded; the rest of the row is
kept as `metadata` (so you can still filter on it). Writes go through the bulk API in
batches of 100.

**Limitation:** memory text is capped at 10 000 chars (LongMem's `MemoryCreate` limit);
very long document bodies are truncated. To ingest large documents with chunking +
transcription, use the file-based path (`connectors/sharepoint` or the `/drop` API)
instead — that splits big files into multiple searchable memories.

MIT licensed. dlt is Apache-2.0; this destination embeds nothing license-restricted.
