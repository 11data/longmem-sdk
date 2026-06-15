"""longmem-langchain — use LongMem as a LangChain retriever / memory.

    from longmem import Longmem
    from longmem_langchain import make_retriever, save_memory

    client = Longmem(api_key="mv_...")
    retriever = make_retriever(client, collection="docs", k=5)
    docs = retriever.invoke("what did we decide about pricing?")
    save_memory(client, "We settled on usage-based pricing.", collection="decisions")

langchain-core is an optional extra; the mapping core works without it.
"""

from .mapping import hit_to_document_parts, hits_to_document_parts
from .retriever import make_retriever, save_memory

__all__ = ["make_retriever", "save_memory", "hit_to_document_parts", "hits_to_document_parts"]
__version__ = "0.2.0"
