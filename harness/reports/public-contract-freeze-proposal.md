# 公共契约冻结提案（M4 · 待发起者批准）

> 依据 AGENTS.md §0.5：「仅对外暴露给用户/外部适配器/跨仓库的契约需冻结；
> 冻结时机为首次公开发布或被外部依赖前；变更须提案、更新 `COMPAT.md` 与回归
> 测试，并经发起者（人类）批准。」本提案即该流程的第一份正式提案。

## 1. 拟冻结的公共契约面

| 契约面 | 范围（公开符号 / 行为锚点） | 现有回归保护 |
|---|---|---|
| 消息类型 | `SystemMessage` / `HumanMessage` / `AIMessage` / `AIMessageChunk` / `ToolMessage` / `ToolMessageChunk` / `RemoveMessage` 字段与 `type` 判别值；`add_messages` 归约语义；`content` ↔ `content_blocks` 往返 | `tests/test_messages.py`；差分 `test_diff_messages.py`（8 场景） |
| Tool 契约 | `Tool`（name / description / args_schema / func / return_direct / afunc）、`@tool` 推导规则、注入参数（Q52）、`ToolCallRequest`、工具节点错误归一（Q55） | `tests/test_tools.py`；差分 `test_diff_tools.py`（8 场景） |
| Model 契约 | `BaseChatModel`（invoke / ainvoke / stream / astream / bind_tools / batch / abatch / with_structured_output）、`ModelProfile`、统一错误族、结构化输出双策略 | `tests/test_chat_models.py`、`test_structured_output.py`、`test_structured_streaming.py`、`test_conformance.py`；差分 `test_diff_chat_models.py` / `test_diff_m2.py` |
| Agent / Goal 行为 | `create_agent` 参数与默认拓扑、强制 Goal 评审语义（Verdict / max_rounds / continuation）、Middleware 双轨顺序与钩子契约 | `tests/test_agents.py`、`test_goal.py`、`test_middleware*.py`、conformance 套件 |
| freegraph 接口映射 | `freegraph>=0.0.7,<0.1` 版本基线（Q28 基线 0.0.6 经 M1 增量提升）；checkpointer / store / interrupt / stream / Runtime 注入映射；`TypeCodec` 消息登记 | `tests/test_persistence.py`、`test_agents.py` 图映射断言、conformance |
| 配置映射 | `RunConfig` 九字段对齐、`configurable` / `thread_id` 兼容写法、context 一等公民（Q31–Q33） | `tests/test_agents.py`、`test_persistence.py` |

## 2. 冻结声明（拟写入 COMPAT.md 顶部）

> **冻结声明（M4）**：上表六个契约面自首次公开发布（或首个外部依赖方接入）
> 起冻结。冻结后的不兼容变更必须：① 本文件式提案 → 发起者批准；② 更新
> `COMPAT.md` 与 `CHANGELOG.md`；③ 补回归 / 差分测试后再合入。兼容新增
> （additive）不受限，但须登记 COMPAT 对应行。

## 3. 冻结后变更流程

1. 提案：在本目录新增 `contract-change-<topic>.md`（动机 / 影响面 / 迁移方案 / 回归计划）；
2. 发起者批准（AGENTS.md §0.1 / §0.3 审批流）；
3. 实现 + 回归 + 差分复跑；`COMPAT.md` / `CHANGELOG.md` 同步；
4. 版本号按 SemVer 风格递增（0.x 阶段不兼容变更递增 minor 并在 CHANGELOG 标注 BREAKING）。

## 4. 待发起者裁定的关联事项

- **是否批准冻结**（或调整冻结面 / 冻结时机）；
- **版本目标**：占位 `0.0.1` 之后的首个能力版本建议 `0.1.0`（M1–M3 能力齐备）；
  是否同时准备 PyPI 发布（Trusted Publishing 演练）或暂不发布。