# 测试与离线验收

**简体中文** · [English](../en/testing.md)

freechain 的测试哲学：**离线优先、fake/mock 契约、门禁保护承诺**。

## 离线模型夹具

```python
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage

model = FakeChatModel(
    [
        AIMessage(content="", tool_calls=[{"id": "1", "name": "add", "args": {"a": 1, "b": 2}}]),
        AIMessage(content="3"),
        ValueError("transient"),  # 也可回放异常
    ],
    review_response=AIMessage(content="DONE"),  # Goal 评审通道，不占主队列
)
model.calls  # 每次调用记录（messages / kwargs / stream），供断言
```

- 回放消息序列 / 块序列 / 异常；`invoke` 自动聚合块、`stream` 逐块；
- Goal 评审请求带 `GOAL_REVIEW_MARKER`，不消耗主响应队列；
- 自定义模型能力：`capabilities=` / `profile=`（结构化输出路径测试）。

## 测试分层（与 CI 门禁对应）

| 层 | 内容 |
|---|---|
| 单元 / 契约 | 消息、工具、schema、middleware / Goal 状态机、序列化 |
| conformance | 每内置中间件 sync / async 对等；适配器契约套件（`freechain.chat_models.conformance`） |
| 差分 | 对 LangChain 1.7.1 重叠行为 39 场景（`tests/differential/`，未装上游整体 skip） |
| 集成 / live | 真实 provider 冒烟（`tests/live/`，env-gated，核心 CI 禁跑） |
| 门禁 | 零出站 socket 门禁、源码策略扫描（env 读取 / typing 上限 / 网络导入）、依赖闭包 + 许可证、打包纯度、隔离 venv 导入 |

## live 冒烟（显式启用）

```bash
export FREECHAIN_LIVE_DEEPSEEK_API_KEY=sk-...
export FREECHAIN_LIVE_MINIMAX_API_KEY=sk-...
uv run pytest tests/live -v
```

未设凭证整批 skip；凭据只从环境读入**该测试进程**，不落盘。

## 给中间件作者

- 新中间件必须带：契约测试 + sync/async conformance 用例（`tests/test_middleware_conformance.py` 模式）；
- 节点轨钩子注意按需编译语义与顺序（before 正序 / after 逆序 / wrap 外→内）；
- 控制流信号（`GraphInterrupt` / `ParentCommand` / `ToolMiddlewareError`）不得被吞。

## 跑全量

```bash
uv run pytest            # 565+ passed（live 未设凭证 skip）
uv run ruff check . && uv run ruff format --check . && uv run mypy
```

相关：[Quickstart](quickstart.md) · [设计理念](philosophy.md)