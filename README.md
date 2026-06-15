# LongMem SDKs & Connectors

Official open-source client SDKs, data connectors, and developer documentation for
**[LongMem](https://longmem.dev)** — a vector-memory API for AI agents. Store, search,
and manage long-term memories using hybrid semantic + keyword retrieval.

> This repository contains the **client libraries, connectors, and docs**. The hosted
> API lives at **[longmem.dev](https://longmem.dev)**. You only need an API key
> (`Authorization: Bearer mv_<key>`) to get started.

## What's here

| Path | Description |
|---|---|
| `sdk/python` | Python client (`longmem`) |
| `sdk/js` | JavaScript / TypeScript client (`longmem`) |
| `sdk/langchain` | LangChain retriever + adapter (`longmem-langchain`) |
| `sdk/vercel-ai` | Vercel AI SDK adapter (`@longmem/vercel-ai`) |
| `connectors/dlt-longmem` | [dlt](https://dlthub.com) destination — load any source into LongMem |
| `connectors/{slack,notion,gdrive,gmail,hubspot,linear,confluence,sharepoint,postgres}` | Source ingestion pipelines |
| `docs/` | API reference, architecture, and self-hosting docs |

## Install (from source)

The packages are currently **install-from-source** (PyPI / npm publishing is pending).

**Python**

```bash
pip install "git+https://github.com/11data/longmem-sdk#subdirectory=sdk/python"
```

**JavaScript / TypeScript**

```bash
npm i github:11data/longmem-sdk#path:sdk/js
```

See each package's `README.md` for usage, and [`RELEASING.md`](./RELEASING.md) for the
versioning/publishing process.

## Quick start (Python)

```python
from longmem import LongMem

client = LongMem(api_key="mv_...")              # get a key at longmem.dev
client.store("Ada prefers dark mode and concise replies.")
hits = client.search("what are Ada's UI preferences?")
print(hits[0].text)
```

## Documentation

Full docs: **[longmem.dev](https://longmem.dev)** · API reference and architecture notes
live under [`docs/`](./docs).

## License

[MIT](./LICENSE) © 2026 11data
