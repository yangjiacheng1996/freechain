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
`replace_all=True` required for multiple matches) / `delete_file` (single
regular files only; directories are refused, never recursive) /
`move_file(source, destination, overwrite=False)` (move/rename within the
root; parent directories created; overwriting requires `overwrite=True`) /
`apply_patch(patch)` (strict unified-diff text patch; all-or-nothing, atomic
writes). `read_only=True` injects only the read-only tools.

Security: virtual absolute paths (`"/" = root`); `..` / `~` / absolute-path
escapes are rejected; symlinks resolving outside the root are always rejected;
invalid UTF-8 / missing files become error ToolMessages; `delete_file` /
`move_file` / `apply_patch` also refuse symlink targets. **Write tools are
recommended to be paired with [HITL](hitl.md) or a [tool permission
policy](tool-permission.md) for approval** (Q90).

### `apply_patch` supported subset (strict; nothing ignored silently)

- Supported: `---` / `+++` headers (strip `a/` `b/` prefixes; `diff --git`
  lines tolerated), `@@ -l,s +l,s @@` hunks (context / remove / add lines);
  multiple files, multiple hunks; paths relative to the workspace root;
- Not supported (explicit `ToolException`, zero changes): file creation /
  deletion (`/dev/null`), renames, insertion-only hunks (`old_count=0`),
  `\ No newline at end of file` markers, binary patches;
- Exact matching: hunks must match the declared line numbers and context line
  by line (no fuzz / offset search); hunks must be ascending and non-overlapping;
- Atomicity: parse + validate everything first (any failure writes nothing),
  then per-file "same-directory temp file + `os.replace`" atomic replace;
  returns a per-file `+N -M` and hunk-count summary.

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