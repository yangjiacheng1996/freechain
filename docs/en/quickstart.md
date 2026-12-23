# Quickstart

**English** · [简体中文](../quickstart.md)

> Translated from the Chinese documentation of freechain 0.1.1. The English
> mirror is filled in chapter by chapter; links to chapters that are not yet
> translated point to the Chinese originals.

> Goal: run both paths — offline with zero keys, and a real model — in five
> minutes. No source code reading required.

## 1. Installation

```bash
# Python >= 3.11
uv sync                      # development inside this repository
# or
pip install freegraph pydantic httpx anyio   # the base deps are just these four (zero vendor SDKs)
```

> `freechain` is published on PyPI: `0.0.1` is a name-reservation placeholder,
> `0.1.0` was yanked, and **`0.1.1` is the current usable release**
> (`pip install freechain`).

## 2. Running offline (zero keys, same as CI)

```python
from freechain.agents import create_agent
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage
from freechain.tools import tool


@tool
def get_weather(city: str) -> str:
    """Return the weather for a city."""
    return f"{city}: sunny"


# Replay-style fake model: call the tool first, then give the final answer
model = FakeChatModel(
    [
        AIMessage(
            content="", tool_calls=[{"id": "1", "name": "get_weather", "args": {"city": "Beijing"}}]
        ),
        AIMessage(content="Beijing is sunny"),
    ]
)

agent = create_agent(model, [get_weather])
result = agent.invoke({"messages": [HumanMessage("Weather in Beijing?")]})
print(result["messages"][-1].content)  # Beijing is sunny
```

Run the repository examples (the same closed loop + two-turn checkpoint
memory):

```bash
uv run python examples/quickstart.py        # M1 trunk tour
uv run python examples/middleware_tour.py   # M3 middleware tour
```

## 3. A real model (credentials passed explicitly)

```python
from freechain.agents import create_agent
from freechain.chat_models import init_chat_model
from freechain.tools import tool


@tool
def get_weather(city: str) -> str:
    """Return the weather for a city."""
    return f"{city}: sunny"


model = init_chat_model("deepseek:deepseek-flash", api_key="sk-...")
# minimax: init_chat_model("minimax:MiniMax-M4", api_key="sk-...")

agent = create_agent(model, [get_weather])
print(agent.invoke({"messages": [{"role": "user", "content": "Weather in Beijing?"}]}))
```

**Credentials red line**: freechain never reads environment variables;
`api_key` / `base_url` / `headers` must be passed explicitly. Without
credentials there is no implicit network activity whatsoever.

## 3.5 Common pitfall: don't name your script `freechain.py`

Python puts the script's directory at `sys.path[0]`. If your script is named
`freechain.py`, `import freechain` resolves to **the script itself** (a module,
not a package), shadowing the installed wheel:

```
ModuleNotFoundError: No module named 'freechain.agents'; 'freechain' is not a package
```

(The same applies to any script named after a package: `pydantic.py`,
`httpx.py`, …). Rename the script (e.g. `run_agent.py`); to verify the install
is intact, run from any other directory:
`python -c "import freechain; print(freechain.__version__)"`.

## 4. Adding reliability and governance (optional; mount middleware as needed)

```python
from freegraph.persistence import MemorySaver

from freechain.agents import create_agent
from freechain.agents.middleware import (
    HumanInTheLoopMiddleware,
    ModelRetryMiddleware,
    PIIMiddleware,
)

agent = create_agent(
    model,
    [get_weather, delete_file],
    middleware=[
        ModelRetryMiddleware(max_retries=2),  # auto-retry failed model calls
        PIIMiddleware("email", strategy="redact"),  # redact email addresses
        HumanInTheLoopMiddleware({"delete_file": True}),  # human approval before deletion
    ],
    checkpointer=MemorySaver(),  # HITL interrupt/resume requires a checkpointer
)
```

For each middleware's capabilities, options, and pitfalls, see the
[Harness capabilities chapter](../harness/index.md) *(Chinese for now)*.

## 5. Next steps

- Details of every capability: [Concepts](../index.md#概念篇concepts) /
  [Harness chapter](../index.md#harness-能力篇harness) *(Chinese for now)*
- Migrating from LangChain: [Migration guide](../migration.md) *(Chinese for now)*
- Behavioral differences vs. LangChain: [`COMPAT.md`](../../COMPAT.md)