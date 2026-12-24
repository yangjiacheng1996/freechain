"""freechain — LangChain 的自由替代品（Framework 层）。

基于 freegraph 图运行内核的 Framework 层：消息体系、工具系统、模型抽象与零 SDK
OpenAI-compatible HTTP 适配器、结构化输出、ReAct Agent Loop（强制 Goal 评审 +
Middleware）与 SQLite checkpoint 持久化。

三条对外承诺（与 freegraph 同源）：

* **零账号** —— 无需 LangSmith 账号、API key 或 license key；
* **零出站** —— freechain 自身不主动发起任何出站连接，且不阻断用户代码出网；
* **零 LangChain 依赖** —— 依赖闭包中无 ``langsmith`` / ``langchain*`` / ``langgraph*``。

架构分工：``freechain``（Framework 层：模型抽象 / 工具 / 消息体系 / agent 装配）
构建于 ``freegraph``（Runtime 层：状态模型 / 节点 / 边与路由 / 运行时 / 可观测）之上。

历史说明：PyPI 上的 0.0.1 最初为发行名占位版（仅返回版本号）；M1 / M2 起上述框架层能力已落地
（详见 README 与 COMPAT.md）。
"""

from __future__ import annotations

__all__ = ["__version__"]

__version__ = "0.1.2"
