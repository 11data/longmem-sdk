# longmem-langchain

Use [LongMem](https://longmem.dev) as a LangChain retriever and memory store. Wraps the
zero-dep LongMem Python SDK; `langchain-core` is an optional extra.

```bash
pip install -e sdk/python                 # the LongMem SDK
pip install -e "sdk/langchain[langchain]" # this adapter + langchain-core
```

## Retrieve

```python
from longmem import Longmem
from longmem_langchain import make_retriever

client = Longmem(api_key="mv_...")
retriever = make_retriever(client, collection="docs", k=5, mode="hybrid")

docs = retriever.invoke("what did we decide about pricing?")
for d in docs:
    print(d.page_content, d.metadata["score"])
```

Each LongMem hit becomes a `Document`: `page_content` is the memory text; `metadata`
carries `id`, `score`, `category`, `importance`, `source`, `collection`, `created_at`,
and the memory's own metadata under `memory_metadata`.

## Remember

```python
from longmem_langchain import save_memory
save_memory(client, "We settled on usage-based pricing.", collection="decisions")
```

`save_memory` routes through `/remember`, so graph extraction supersedes/expires facts.

## Notes

- The mapping core (`longmem_langchain.mapping`) is dependency-free and unit-tested;
  `make_retriever` imports `langchain-core` lazily and raises a clear error if the extra
  isn't installed.
- License: MIT.
