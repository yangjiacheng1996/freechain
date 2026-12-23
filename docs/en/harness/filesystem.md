# Filesystem

**English** · [简体中文](../../zh/harness/filesystem.md)

> Translated from the Chinese documentation of freechain 0.1.1.

Two middleware cover the file scenarios, both with **explicit `root_path`
root-scoped isolation** (no root, no activation; never implicitly touching
anything outside the working directory).

## FilesystemMiddleware (read/write/edit)

```python
from freechain.agents.middleware import FilesystemMiddleware

agent = create_agent(
    model,
    tools,
    middleware=[FilesystemMiddleware("./workspace", read_only=False)],
)
```

Injected tools: `ls` / `read_file` (offset / limit) / `write_file` (creates
parent directories automatically) / `edit_file` (exact replacement;
`replace_all=True` required for multiple matches). `read_only=True` injects
only the read-only tools.

Security: virtual absolute paths (`"/" = root`); `..` / `~` / absolute-path
escapes are rejected; symlinks resolving outside the root are always rejected;
invalid UTF-8 / missing files become error ToolMessages. **Write tools are
recommended to be paired with [HITL](hitl.md) approval** (Q90).

## FilesystemFileSearchMiddleware (search)

```python
from freechain.agents.middleware import FilesystemFileSearchMiddleware

agent = create_agent(
    model,
    tools,
    middleware=[FilesystemFileSearchMiddleware(root_path="./workspace")],
)
```

Injected tools: `glob_search(pattern, path)` (sorted by mtime descending) /
`grep_search(pattern, path, include, output_mode)` (`files_with_matches` /
`content` / `count`; `include` supports `*.{py,txt}` brace expansion). grep
uses ripgrep (`rg --json`) by default; without `rg` or with
`use_ripgrep=False` it falls back to pure Python; both paths yield identical
results.

Security: path traversal / symlinks outside the root / oversized files
(`max_file_size_mb`) are always excluded.

## Pitfalls

- Both middleware can be mounted together (no tool-name conflicts);
- Paths are **virtual**: the model sees `/src/a.py`, not the host absolute
  path;
- The search tools add zero graph nodes (pure wrapping + tool injection).

Related: [Tools](../concepts/tools.md) · [HITL](hitl.md) ·
[Shell](shell.md)