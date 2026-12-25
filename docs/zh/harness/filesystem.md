# 文件系统

**简体中文** · [English](../../en/harness/filesystem.md)

两个中间件覆盖文件场景，全部**显式 `root_path` 根目录隔离**（无 root 不启用，
绝不隐式触达工作目录之外）。

## FilesystemMiddleware（读写编辑）

```python
from freechain.agents.middleware import FilesystemMiddleware

agent = create_agent(
    model,
    tools,
    middleware=[FilesystemMiddleware("./workspace", read_only=False)],
)
```

注入工具：`ls` / `read_file`（offset / limit）/ `write_file`（自动建父目录）/
`edit_file`（精确替换；多处需 `replace_all=True`）/ `delete_file`（只删单个普通
文件，目录拒绝、绝不递归）/ `move_file(source, destination, overwrite=False)`
（根内移动/重命名，自动建父目录；目标存在需 `overwrite=True`）/ `apply_patch(patch)`
（严格统一 diff 文本补丁，全有或全无、原子写）。`read_only=True` 只注入只读工具。

安全：虚拟绝对路径（`"/" = root`）；拒绝 `..` / `~` / 绝对逃逸；symlink 解析后
越界一律拒绝；非法 UTF-8 / 缺失文件转 error ToolMessage；`delete_file` /
`move_file` / `apply_patch` 还拒绝 symlink 目标。**写工具建议搭配
[HITL](hitl.md) 或 [权限策略](tool-permission.md) 审批**（Q90）。

### `apply_patch` 支持边界（严格子集，不静默忽略）

- 支持：`---` / `+++` 头（剥 `a/` `b/` 前缀；容忍 `diff --git` 行）、`@@ -l,s +l,s @@`
  hunk（上下文 / 删 / 增行）；多文件、多 hunk；路径相对根目录；
- 不支持（明确 `ToolException`，零改动）：新建/删除文件（`/dev/null`）、重命名、
  插入型 hunk（`old_count=0`）、`\ No newline at end of file` 标记、二进制；
- 精确匹配：hunk 必须按声明行号与上下文逐行匹配（无 fuzz / 偏移搜索）；hunk 按
  升序且不重叠；
- 原子性：先全量解析 + 校验（任何失败 → 整体不写），再逐文件「同目录临时文件 +
  `os.replace`」原子替换；返回每个文件的 `+N -M` 与 hunk 数摘要。

## FilesystemFileSearchMiddleware（搜索）

```python
from freechain.agents.middleware import FilesystemFileSearchMiddleware

agent = create_agent(
    model,
    tools,
    middleware=[FilesystemFileSearchMiddleware(root_path="./workspace")],
)
```

注入工具：`glob_search(pattern, path)`（按 mtime 降序）/ `grep_search(pattern,
path, include, output_mode)`（`files_with_matches` / `content` / `count`；
`include` 支持 `*.{py,txt}` 花括号展开）。grep 默认 ripgrep（`rg --json`），
无 `rg` 或 `use_ripgrep=False` 回退纯 Python；两路径结果一致。

安全：路径穿越 / 根外 symlink / 超大文件（`max_file_size_mb`）一律排除。

## 坑

- 两个中间件可同挂（工具名不冲突）；
- 路径是**虚拟**的：模型看到 `/src/a.py` 而非宿主绝对路径；
- 搜索工具零图节点（纯包装 + 工具注入）。

相关：[工具](../concepts/tools.md) · [HITL](hitl.md) · [Shell](shell.md)