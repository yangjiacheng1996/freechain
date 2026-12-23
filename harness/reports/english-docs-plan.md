# 英文文档跟进计划（docs English pass）

> 状态：待启动（v0.1.1 发布后执行）。本计划不阻塞任何发布。
> 依据：README 第 62 行已披露「Docs chapters are currently in Chinese; an English docs pass is planned.」

## 1. 目标与范围

**目标**：为全部用户文档提供英文版，使英文用户（freechain 的首要定位人群——不想引入
LangChain 的 Python 开发者）能获得与中文版同等完整的阅读体验。

**范围内（26 个文件，约 1430 行 / 41 KB）**：

| 组 | 文件 | 行数 | 备注 |
|---|---|---|---|
| 入口 | `docs/index.md` | 63 | 阅读路径表 + 总览，需重写链接 |
| 入门 | `docs/quickstart.md` | 120 | 含「脚本不要叫 freechain.py」坑位小节 |
| 理念 | `docs/philosophy.md` | 114 | 文风要求最高 |
| 迁移 | `docs/migration.md` | 40 | 大量 LangChain 对照术语 |
| 测试 | `docs/testing.md` | 58 | 门禁/差分术语多 |
| concepts/ | 9 章（agents, goal, messages, middleware, models, persistence, streaming, structured-output, tools） | 48–69/章 | 核心契约术语 |
| harness/ | 10 个文件（index + 9 特性） | 29–69/章 | 中间件能力参考 |
| providers/ | 2 个文件（mcp, openai-compatible） | 48–50 | 适配器契约 |

**范围外**：README 体系（已 16 语）、`COMPAT.md` / `CHANGELOG.md` / `RELEASING.md`
（工程文档，维持英文现状即可——它们本来就是英文）、`AGENTS.md`（宪法，不动）、
`docs/assets/`（SVG 直接复用，不重绘）。

## 2. 布局决策（发起者已确认：方案 A，2026-12-23）

**方案 A（已定）：`docs/en/` 镜像目录**

```
docs/
  index.md          # 中文（现状，权威源）
  en/
    index.md        # 英文镜像 + 顶部语言切换条
    quickstart.md
    concepts/...
    harness/...
    providers/...
```

- 与 `docs/readme/`（README 多语）先例一致：根 README 英文为默认语言，
  用户文档中文为默认、英文为镜像；
- 中文版保持权威源（authoritative source），英文版页首标注
  「Translated from the Chinese documentation of freechain 0.1.1」；
- 链接改写：镜像内相对链接指向 `en/` 内对应文件；指向上层工程文档
  （`COMPAT.md` 等）的链接用 `../../` 回指；与 zh-CN README 的链接改写做法相同。

**方案 B（备选）：每文件 `.en.md` 后缀**——目录不加深，但 26 个 `.en.md` 会让
`docs/` 根目录噪音翻倍，且切换器逻辑更碎。不推荐。

**语言切换条**：中文页首与英文页首各加一行
`简体中文 | English`（仿 README 第 8 行切换器），仅两个语言时保持极简。

## 3. 翻译与一致性规则

1. **代码块一字不动**：所有 ``` 围栏内容（含注释里的中文示例输出）原样保留；
   代码注释本身是英文的不动，中文注释随译文翻译但保持与代码行为一致。
2. **API 符号不译**：`create_agent` / `HumanMessage` / `add_messages` /
   `wrap_tool_call` 等一律原文；术语首次出现可附中文注（仅中文版反向需要）。
3. **术语表**（与 `COMPAT.md` 对齐，翻译前固化）：
   - State（材料包）→ State；Node → Node；Edge → Edge；
   - 归约 → reduction / reducer；归一化 → normalization；
   - 中间件 → middleware；包装轨/节点轨 → wrapper track / node track；
   - 强制 Goal → mandatory Goal review；空闲边界 → idle boundary；
   - 零出站 → zero active egress；冻结面 → frozen surface；
   - 判词 SAME/STRICTER/DIFF 保持英文大写。
4. **宪法表述保持一致**：四条承诺（零账号/零 license key/零主动出站/零 LangChain
   依赖）在英文中固定为 "zero accounts, zero license keys, zero active egress,
   zero LangChain dependency"（与 README 现行措辞一致）。
5. **独立实现声明**：philosophy / index 英文版保留「independent implementation,
   not a LangChain Inc. product」表述（Q88 商标红线）。
6. **示例输出**：中文示例里的中文对话（如「北京天气？」）在英文版替换为英文对话
   （"Weather in Beijing?"），保持示例可跑性语义不变。

## 4. 分期执行（Sub Agent 并行，文件不重叠）

| 阶段 | 内容 | 验收标准 |
|---|---|---|
| **P1 入口与主干** | `en/index.md`、`en/quickstart.md`、concepts/ 9 章（11 个文件） | 链接全通；quickstart 英文步骤与中文逐条等价；术语表 100% 命中 |
| **P2 能力参考** | harness/ 10 个文件 + providers/ 2 个文件（12 个文件） | 与 README 特性表 24 项一一对应；代码块零改动校验通过 |
| **P3 高阶与收口** | `en/philosophy.md`、`en/migration.md`、`en/testing.md` + 全量切换器 + README 披露更新（3 个文件 + 收尾） | 文风评审通过；`README.md` 第 62 行披露改为「English docs available at docs/en/」；roadmap 勾选 |

- 每期一个 Sub Agent（general），文件集互不重叠；PM 统一审查 + 跑门禁；
- P1 先产出 1 个样板章（建议 `quickstart.md`）交发起者过目定调，再批量铺开；
- 每期结束跑：链接检查（相对链接可达）、代码块 diff 校验（与中文版逐字节一致）、
  术语一致性扫描（术语表反向 grep）。

## 5. 质量门禁（自动化，进 CI 可选）

1. **链接检查脚本**（`scripts/check_docs_links.py` 级别，~30 行）：扫描
   `docs/en/**` 所有相对链接可达性；纳入现有门禁或独立脚本；
2. **代码块一致性**：脚本比对中英版同名文件的所有 ``` 块内容哈希一致；
3. **术语扫描**：禁用译法黑名单（如把 middleware 译成「中件」、把 idle boundary
   译成「空闲边缘」）grep 报错；
4. **打包纯度不受影响**：`docs/` 本就不进 wheel/sdist（Q94），英文镜像零风险。

## 6. 工作量与排期

- 翻译产出：26 文件 ≈ 41 KB，Sub Agent 批量产出 + PM 审查，预计 3 个会话日内完成
  （P1 样板定调 0.5 日，P1/P2 各 1 日，P3 + 门禁 0.5–1 日）；
- 发起者介入点：① 布局方案确认（A/B）；② P1 样板章定调；③ P3 完成后总验收；
- **不阻塞 v0.1.1 发布**；发布后第一个工作窗口即可启动 P1。

## 7. 风险与边界

- 中文版是权威源：英文版发现与代码行为不符时，**先修中文版再同步英文**，禁止
  英文版私自「改进」语义；
- 不触碰 `AGENTS.md`；不触碰公共 API；不新增依赖（纯文本工作）；
- 翻译质量底线：philosophy / migration 两章由 PM 逐段人工过（文风与准确性权重最高），
  其余章 Sub Agent 批量 + PM 抽查 20%。