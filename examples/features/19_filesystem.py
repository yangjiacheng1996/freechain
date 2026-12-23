"""Feature demo 19: filesystem tools & search (offline)."""

from __future__ import annotations

import tempfile

from _common import banner, done

from freechain.agents.middleware import FilesystemFileSearchMiddleware, FilesystemMiddleware


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        banner("filesystem: scoped read/write/edit + glob/grep search")
        fs = FilesystemMiddleware(tmp)
        tools = {t.name: t for t in fs.tools}
        wrote = tools["write_file"].invoke({"path": "a/b.txt", "content": "hello world"})
        print(f"  write: {wrote!r}")
        print(f"  read:  {tools['read_file'].invoke({'path': '/a/b.txt'})!r}")
        edited = tools["edit_file"].invoke(
            {"path": "/a/b.txt", "old_string": "hello", "new_string": "hi"}
        )
        print(f"  edit:  {edited!r}")
        print(f"  ls:    {tools['ls'].invoke({'path': '/'})!r}")
        search = FilesystemFileSearchMiddleware(root_path=tmp)
        stools = {t.name: t for t in search.tools}
        print(f"  glob:  {stools['glob_search'].invoke({'pattern': '**/*.txt'})!r}")
        print(f"  grep:  {stools['grep_search'].invoke({'pattern': 'hi'})!r}")
    done("19_filesystem")


if __name__ == "__main__":
    main()
