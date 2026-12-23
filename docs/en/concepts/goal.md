# Mandatory Goal review

**English** · [简体中文](../../zh/concepts/goal.md)

> Translated from the Chinese documentation of freechain 0.1.1.

The Goal plugin answers one question: **the model says it is done — is it really
done?** It runs mandatorily at the idle boundary whenever the loop tries to wrap
up, preventing "false completion".

## Semantics

- Trigger: when the model returns without `tool_calls` (about to wrap up);
- Reviewer: a standalone model call + structured verdict; it looks only at
  session evidence (tool results / command output / file contents) and never
  trusts the assistant's claim of completion;
- Verdict: `done` / `continue` / `blocked` / `paused` / `wait`;
- `continue` → a synthetic continuation message (with the reason it is not
  finished / a suggested next step) is injected and the loop resumes;
- Guardrails: `max_rounds` caps the number of continuation rounds; user stop
  takes priority;

## The reviewer is replaceable

```python
from freechain.agents import create_agent, DefaultGoalReviewer, ModelGoalReviewer

agent = create_agent(model, tools)  # default ModelGoalReviewer (model-based review)
agent = create_agent(model, tools, goal_reviewer=DefaultGoalReviewer())  # zero calls, straight to done
agent = create_agent(model, tools, goal_reviewer=MyRuleReviewer())  # any custom judge
```

- `ModelGoalReviewer` (default): one extra standalone model call at every idle
  boundary; lenient parsing (CONTINUE / DONE keywords); in tests, control it with
  `FakeChatModel.review_response`;
- `DefaultGoalReviewer`: conservatively confirms done, zero extra calls;
- Custom: implement `review(messages, objective) -> Verdict`; rule-based
  acceptance checks (running tests / lint) are legitimate reviewers too.

## Pitfalls

- Review is **mandatory**: to opt out, pass `DefaultGoalReviewer` explicitly or a
  custom zero-call judge;
- `objective` defaults to the first user message; pass it explicitly for
  multi-turn sessions;
- The `max_rounds` count is carried by continuation message markers (it
  accumulates per session across checkpoint resumes).

Related: [Agent](agents.md) · [middleware](middleware.md)