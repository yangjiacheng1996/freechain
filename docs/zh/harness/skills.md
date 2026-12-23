# Skills 技能

**简体中文** · [English](../../en/harness/skills.md)

把「技能目录」（`SKILL.md`：frontmatter `name` / `description` + 正文指令）变成
Agent 可**渐进披露**的能力：系统提示只列清单，模型按需加载完整指令。

## 用法

```python
from freechain.agents.middleware import SkillsMiddleware

agent = create_agent(
    model,
    tools,
    middleware=[SkillsMiddleware("./skills")],  # 目录或目录列表
)
```

- 扫描根级 `SKILL.md` 与一级子目录下的 `SKILL.md`；
- `dynamic_prompt` 注入技能清单（name + description）；
- 注入 `load_skill(name)` 工具返回完整正文；
- **热重载**：每次访问重新扫描，改技能文件无需重启（Q57）。

## 技能 → 工具契约（SkillsAdapter）

```python
from freechain.agents.middleware import SkillsAdapter

adapter = SkillsAdapter("./skills", tool_prefix="skill_")
agent = create_agent(model, tools=[*adapter.tools()])  # 每技能一个零参工具
# 或渐进披露：
agent = create_agent(model, tools=[adapter.loader_tool()])
```

`SkillsAdapter` 也可接 loader callable（动态技能源）。

## 错误与坑

- 目录不存在 / 重复技能名 / 畸形 frontmatter → 显式 `ValueError`；
- frontmatter 解析为内置简化 `key: value`（无 YAML 依赖）；
- 技能目录是**显式配置**的可信路径，不做隐式全盘扫描。

相关：[middleware 机制](../concepts/middleware.md) · [工具](../concepts/tools.md)