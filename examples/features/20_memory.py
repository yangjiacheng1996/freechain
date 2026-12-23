"""Feature demo 20: long-term memory via Store (offline)."""

from __future__ import annotations

from _common import banner, done
from freegraph.persistence import InMemoryStore

from freechain.agents.middleware import MemoryMiddleware


def main() -> None:
    banner("memory: store-backed write / read / search / delete")
    store = InMemoryStore()
    mw = MemoryMiddleware(namespace=("demo",))
    tools = {t.name: t for t in mw.tools}
    from freechain.tools import ToolRuntime

    rt = ToolRuntime(store=store)
    wrote = tools["write_memory"].invoke({"key": "k", "content": "likes tea"}, runtime=rt)
    print(f"  write:  {wrote!r}")
    print(f"  read:   {tools['read_memory'].invoke({'key': 'k'}, runtime=rt)!r}")
    print(f"  search: {tools['search_memories'].invoke({'query': 'tea'}, runtime=rt)!r}")
    print(f"  delete: {tools['delete_memory'].invoke({'key': 'k'}, runtime=rt)!r}")
    done("20_memory")


if __name__ == "__main__":
    main()
