"""freechain — LangChain 的自由替代品（Framework 层）。

**v0.0.1 是「占位版」（name-reservation placeholder）**：本次发布只为在 PyPI 上
锁定 ``freechain`` 这个发行名（发行名 = 导入名），框架层功能尚未实现。

三条对外承诺（与 freegraph 同源）：

* **零账号** —— 无需 LangSmith 账号、API key 或 license key；
* **零出站** —— freechain 自身不主动发起任何出站连接，且不阻断用户代码出网；
* **零 LangChain 依赖** —— 依赖闭包中无 ``langsmith`` / ``langchain*`` / ``langgraph*``。

架构分工：``freechain``（Framework 层：模型抽象 / 工具 / 消息体系 / agent 装配）
构建于 ``freegraph``（Runtime 层：状态模型 / 节点 / 边与路由 / 运行时 / 可观测）之上。
"""

from __future__ import annotations

__all__ = ["__version__"]

__version__ = "0.0.1"
