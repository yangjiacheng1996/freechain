# Structured output

**English** · [简体中文](../../zh/concepts/structured-output.md)

> Translated from the Chinese documentation of freechain 0.1.1.

Make the model return structured data that **passes schema validation**
instead of free-form text. freechain supports both provider-native and
tool-calling strategies, selected automatically from the model's capabilities
or specified explicitly.

## Model level: with_structured_output

```python
from pydantic import BaseModel


class Answer(BaseModel):
    """A scored answer."""

    score: int
    reason: str


structured = model.with_structured_output(Answer, method="json_schema")
# method: "json_schema" | "json_object" | "tool_calling" | None(auto)
value = structured.invoke(messages)  # → an Answer instance (raises StructuredOutputError on validation failure)
```

- The schema accepts Pydantic `BaseModel` / `TypedDict` / JSON-schema dicts;
- Automatic selection follows the preference order in
  `model_profile.structured_output_methods` (json_schema → json_object →
  tool_calling);
- `max_retries` + `retry_hook` retry on parse failure;
- **Streaming**: `structured.stream(...)` yields parseable partial dicts; the
  last item is the validated result.

## Agent level: response_format

```python
agent = create_agent(model, tools, response_format=Answer)
result = agent.invoke({"messages": [...]})
result["structured_response"]  # an Answer instance
```

- `tool_calling` strategy: the schema is exposed as an extra tool; after the
  model call the result is validated and replaced by the final `AIMessage`,
  and Goal review runs as usual;
- Native strategies (json_schema / json_object): every model call carries
  `response_format`; the final text is parsed, validated, and stored in
  `structured_response`;
- Tool-name collisions error explicitly at graph-construction time.

## Pitfalls

- When `json_object` is a **soft-prompt** endpoint (e.g. MiniMax-M4 does not
  enforce response_format), freechain automatically prepends a `SystemMessage`
  explaining the schema to guarantee reliability;
- Validation failures raise `StructuredOutputError` (preserving raw_output /
  schema / validation_error);
- Differences from LangChain (default implementation shape, schema modifier
  keys): see [`COMPAT.md`](../../../COMPAT.md).

Related: [Models](models.md) · [Agent](agents.md)