# Skills

**English** · [简体中文](../../zh/harness/skills.md)

> Translated from the Chinese documentation of freechain 0.1.1.

Turns a skills catalog (`SKILL.md`: frontmatter `name` / `description` + body
instructions) into capabilities the agent can access via **progressive
disclosure**: the system prompt lists only the catalog, and the model loads the
full instructions on demand.

## Usage

```python
from freechain.agents.middleware import SkillsMiddleware

agent = create_agent(
    model,
    tools,
    middleware=[SkillsMiddleware("./skills")],  # a directory or a list of directories
)
```

- Scans root-level `SKILL.md` and `SKILL.md` files under first-level
  subdirectories;
- `dynamic_prompt` injects the skills list (name + description);
- Injects the `load_skill(name)` tool, which returns the full body;
- **Hot-reload**: re-scans on every access; editing skill files needs no
  restart (Q57).

## Skills → tool contract (SkillsAdapter)

```python
from freechain.agents.middleware import SkillsAdapter

adapter = SkillsAdapter("./skills", tool_prefix="skill_")
agent = create_agent(model, tools=[*adapter.tools()])  # one zero-argument tool per skill
# or progressive disclosure:
agent = create_agent(model, tools=[adapter.loader_tool()])
```

`SkillsAdapter` also accepts a loader callable (dynamic skill sources).

## Errors and pitfalls

- Missing directory / duplicate skill names / malformed frontmatter → explicit
  `ValueError`;
- Frontmatter is parsed by a built-in simplified `key: value` parser (no YAML
  dependency);
- Skill directories are **explicitly configured** trusted paths; there is no
  implicit whole-disk scanning.

Related: [middleware](../concepts/middleware.md) · [Tools](../concepts/tools.md)