# 设计理念（Philosophy）

> freechain 存在的目的：让开发者用最小、最稳的原语构建**可靠**的智能体，
> 而不是堆砌抽象。以下信念贯穿全部设计决策（逐条对应 AGENTS.md 的 100 问裁定）。

## 1. 树干优先，叶子按需挂接

先把最小 ReAct 树干打通（messages + tools + model + Agent Loop + Goal +
Middleware + freegraph 映射），以可运行纵向切片验收；HITL、摘要、Harness 工具、
MCP、Providers 等叶子组件按依赖与需要逐步挂接。**不硬切 Feature**：不做重型
spec 拆分，以简短设计说明 + 可运行示例为准。

## 2. 最小原语，不设第二套机制

- 消息 / 工具 / 模型 / 中间件四组原语覆盖全部场景；
- 消息归约器**复用 freegraph 的 `add_messages`**，不写第二套 reducer；
- 工具 schema 与结构化输出**共用同一 Pydantic 校验体系**；
- 不设跨组件统一 `Runnable` 基类；Node / Model / Tool / Middleware 各自最小
  duck-typing 契约，组合交给 freegraph 图。

## 3. 离线优先，零主动出站

框架自身在 import、构造、schema 校验、凭据检查、工具发现等阶段**一律不出网**；
只有用户显式调用模型 / 工具 API 才允许网络请求。没有 telemetry、没有更新检查、
没有隐式发现请求。凭据只走显式参数，**绝不读环境变量**。
CI 以 socket 门禁 + 源码静态扫描强制该承诺。

## 4. 零 LangChain 依赖，但命名兼容

运行期与 LangChain 毫无关系：不 import、不承载其消息 / 工具对象、依赖闭包扫描
禁止出现 `langchain*` / `langgraph*` / `langsmith*` / `deepagents`。
但 v1 范围内的公开符号**尽量与 LangChain v1 同名同签名、关键行为等价**，
降低迁移成本；逐符号差异登记在 [`COMPAT.md`](../COMPAT.md)，并用 39 个差分
场景锚定行为。独立实现声明：非 LangChain Inc. 产品。

## 5. 强制 Goal：不允许「假完成」

Agent 循环在 idle 边界（模型想收尾时）**强制**经过 Goal 评审：独立模型调用
+ 结构化 verdict（done / continue / blocked / paused / wait），只信会话证据、
不信助手自称完成；`max_rounds` 护栏防无限续跑。评审器可替换（规则验收器 /
自定义 judge），但「强制评审」本身不可绕过。

## 6. 可靠性是中间件，不是核心硬编码

重试、回退、限额、审批、脱敏、摘要、上下文清理……全部是**可插拔中间件**；
核心循环保持薄。中间件双轨（节点轨 / 包装轨）有确定的顺序与短路语义，
纯包装中间件零图节点开销。

## 7. 测试保护重构，门禁保护承诺

离线 fake / mock 契约测试 + sync/async conformance + 差分测试 + CI 门禁
（零出站 / 源码策略 / 依赖闭包 / 打包纯度 / 隔离导入 / 许可证扫描）共同保护
可观测行为；人工验收记录落 `harness/`。公共契约按需冻结（见
`harness/reports/public-contract-freeze-proposal.md`）。

## 8. 与 freegraph 的分工

Runtime 层（State / Node / Edge / checkpoint / store / interrupt / stream /
可观测 / 渲染）归 freegraph；freechain 只做 Framework 层（消息 / 工具 / 模型 /
Agent Loop / middleware / 结构化输出 / 配置映射）。freechain 只导入 freegraph
公开面，能力缺失回 freegraph 补齐，**不绕行、不 monkeypatch**。