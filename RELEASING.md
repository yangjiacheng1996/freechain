# 发布手册（RELEASING）

> 目标流程（发起者裁定 2026-12-23）：**从 GitHub Releases 打包，PyPI 跟着自动发布**。
> 全程零 API token / 零密码（PyPI Trusted Publishing，OIDC）。

## 0. 一次性配置（维护者）

1. **GitHub Environment**：仓库 → Settings → Environments → New environment →
   名称 `pypi`（可加保护规则：仅维护者可批准）。
2. **PyPI pending publisher**：PyPI 账号侧边栏 → Publishing → Add GitHub Actions
   publisher：
   - PyPI project name：`freechain`（项目尚不存在时登记为 pending publisher）
   - Repository owner：`yangjiacheng1996`
   - Repository name：`freechain`
   - Workflow filename：`publish.yml`（**不可改名**，否则与 PyPI 登记不匹配）
   - Environment name：`pypi`
3. 首次发布成功后 pending publisher 自动转正，PyPI 项目随之创建。

## 1. 每次发布

```bash
# 1) 版本与文档就绪检查（本地）
#    - pyproject.toml version == 目标版本
#    - CHANGELOG.md 有该版本条目；README / docs 状态一致
#    - 门禁全绿：ruff / mypy / pytest
uv run pytest && uv run mypy && uv run ruff check . && uv run ruff format --check .

# 2) 打 tag 并推送
git tag v0.1.0
git push origin main --tags

# 3) GitHub 上从该 tag 创建 Release（点 Publish release）
```

Release 发布（published）后 `.github/workflows/publish.yml` 自动执行：

1. **Guard**：Release tag 必须等于 `pyproject.toml` 版本（`v0.1.0` ↔ `0.1.0`），不符即失败；
2. **Build**：`uv build` 产出 sdist + wheel；
3. **Verify**：`uvx twine check dist/*` 校验发行元数据；
4. **Attach**：把 wheel / sdist 附加到该 GitHub Release（Release 里可直接下载安装包）；
5. **Publish**：`uv publish --trusted-publishing always` 推到 PyPI。

## 2. 发布后验证

```bash
pip install freechain==0.1.0
python -c "import freechain; print(freechain.__version__)"
```

- PyPI 页面确认版本与 metadata；
- 隔离环境导入冒烟（CI 已有隔离 venv 导入门禁，可复跑 `tests/test_dependency_policy.py`）。

## 3. 故障与回退

- **workflow 失败在 Guard**：tag 与 pyproject 版本不一致 → 改齐后重新打 tag / 重发 Release；
- **Publish 403 / 登记不匹配**：核对 PyPI pending publisher 的 owner / repo / workflow
  文件名 / environment 四要素；GitHub Environment `pypi` 是否存在；
- **误发版本**：PyPI 不支持删版同版本号重传；用下一个 patch 版本修复（0.x SemVer 风格）；
- 手动兜底（不推荐，需临时 API token）：`uv publish`，事后在 PyPI 撤销该 token。

## 4. 与 CI 门禁的关系

- `ci.yml`：push main / PR 跑完整门禁（lint / mypy / 全量测试 / 矩阵 / 隔离导入 / 零出站）；
- `publish.yml`：仅 Release published（或手动 dispatch）触发，且自带 Guard + twine 校验，
  不会在普通 push 上跑。