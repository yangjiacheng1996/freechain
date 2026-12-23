# 设计理念（Philosophy）

**简体中文** · [English](../en/philosophy.md)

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
降低迁移成本；逐符号差异登记在 [`COMPAT.md`](../../COMPAT.md)，并用 39 个差分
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
## 框架自主与锤击循环（发起者观点 2026-12-23 + 行业调研补强）

> 核心主张：**框架握在自己手里，才能被锤；锤击是可靠性的来源。**
> freegraph 被 freechain 锤出 0.0.6（通用 duck-typed 序列化）与 0.0.7
> （checkpoint 类型修正）两版；以后智能体应用也会回头锤 freechain。
> 这个循环要可持续，就必须有契约与门禁保护（见下「两个约束」）。

### 发起者的四个步骤

1. **自己的图 runtime**：智能体可以被打断续跑（interrupt / checkpoint / resume 是
   runtime 原语，不是框架功能）；
2. **智能体框架**：复杂概念统一抽象（消息 / 工具 / 模型 / 中间件四原语），
   Agent Loop 捶打可靠（强制 Goal + 确定顺序的 middleware 双轨 + 测试门禁）；
3. **网页版智能体**：人机交互的唯一方式是浏览器；web 应用可经 Electron 变 GUI 桌面；
4. **基于 web 端打包** GUI / 命令行 / 移动端智能体，实现跨平台兼容。

### 调研补强（行业证据）

- **runtime 原语是护城河**：LangGraph 为 durable execution / resumable streams
  自建 runtime（Agent Server 的 threads / runs + resumable stream 协议）；
  证明「可恢复 / 可中断 / 可流式」属于 runtime 层，框架只做抽象。
- **从简开始、每步取 ground truth、保留人类检查点**：Anthropic《Building Effective
  Agents》主张 workflow 与 agent 权衡、agent 每步从环境获取 ground truth、关键判断
  留人类检查点——对应 freechain 的强制 Goal（只看证据评审）与 HITL 中间件。
- **协议优先、UI 薄**：AG-UI 协议（类型化 JSON 事件：流式 / 工具编排 / HITL /
  状态同步）与 LangGraph Agent Streaming Protocol 表明：UI 层应消费开放事件协议，
  web / 桌面 / 移动都是该协议的薄客户端；不要为浏览器特化核心 API。
- **agent-as-model 是适配器而非核心**：Cherry Studio API 网关（`127.0.0.1:23333`
  把已配置模型 / 智能体能力暴露为 OpenAI / Anthropic 兼容 API + MCP 端点）证明
  「把智能体对外暴露成一个模型」的互操作价值；但它只是说另一种协议的客户端，
  不是人机界面本体。两者共存于同一 agent server 协议层之上。

### 两个约束（PM 附议）

1. **握框架 = 终身维护面**：bug / 安全 / 文档 / 生态自负。约束手段：最小核心 +
   叶子按需挂接（不需要的能力坚决后置）、CI 门禁保护承诺、公共契约按需冻结
   （`COMPAT.md` §0 与冻结提案流程）。
2. **「浏览器唯一」落地为协议优先、UI 薄**：核心对外吐**数据协议**
   （invoke / stream / interrupt / resume / state），web UI / Electron / CLI /
   移动端 / agent-as-model 网关都是该协议的客户端，避免逼出第二套核心。

### 锤击循环的工程化

每次「锤」走统一流程：提案 → 回归 / 差分复跑 → 冻结声明 / CHANGELOG 同步。
锤 runtime 不崩下游（契约基线 C1–C27 + 差分锚定），锤框架不崩应用（公共契约冻结）。

### 来源

- [AG-UI: Agent-User Interaction Protocol](https://docs.ag-ui.com/introduction) ·
  [AG-UI Events](https://docs.ag-ui.com/concepts/events)
- [LangGraph Agent Server / Deployment（Agent Streaming Protocol、resumable streams）](https://docs.langchain.com/oss/javascript/langgraph/deploy.md)
- [Cherry Studio API 网关（23333 端口，OpenAI/Anthropic 兼容 + MCP 端点）](https://github.com/CherryHQ/cherry-studio/blob/main/docs/references/api-gateway/README.md)
- [Anthropic: Building Effective Agents](https://anthropic.com/engineering/building-effective-agents)
