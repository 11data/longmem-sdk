"""LongMem — the privacy-first memory API for AI agents.

    from longmem import Longmem
    mem = Longmem()
    mem.add("Alex prefers dark mode", collection="prefs")
    print(mem.search("what theme does Alex like?"))
"""

from longmem.client import Longmem, LongmemAPIError, LongmemError

__all__ = ["Longmem", "LongmemError", "LongmemAPIError", "__version__"]
__version__ = "0.2.0"
