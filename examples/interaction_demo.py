"""Offline interaction demo: AskUserQuestionMiddleware + ToolPermissionPolicyMiddleware.

Runs with FakeChatModel + MemorySaver — zero network, zero keys.  Shows:

1. the agent asks the user a structured question (single select + text);
   the run pauses at the interrupt, resumes with an answer, and the answers
   come back to the model as JSON;
2. a high-risk tool call is gated by ToolPermissionPolicyMiddleware; the
   human approves it through the same generic interaction protocol.
"""

from __future__ import annotations

from freegraph.persistence import MemorySaver

from freechain.agents import create_agent
from freechain.agents.middleware import (
    AskUserQuestionMiddleware,
    ToolPermissionPolicyMiddleware,
    make_interaction_response,
    resume_with_interaction,
)
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage
from freechain.tools import tool


@tool
def deploy(service: str) -> str:
    """Deploy a service (high-risk side effect)."""
    return f"deployed {service}"


def main() -> None:
    model = FakeChatModel(
        [
            # turn 1: the agent asks a question ...
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "q1",
                        "name": "ask_user_question",
                        "args": {
                            "questions": [
                                {
                                    "id": "env",
                                    "label": "Which environment?",
                                    "type": "single_select",
                                    "options": [
                                        {"value": "staging", "label": "Staging"},
                                        {"value": "prod", "label": "Production"},
                                    ],
                                },
                                {"id": "note", "label": "Release note", "type": "text"},
                            ]
                        },
                    }
                ],
            ),
            AIMessage(content="thanks, got your answers"),
            # turn 2: the agent tries a high-risk tool call
            AIMessage(
                content="",
                tool_calls=[{"id": "d1", "name": "deploy", "args": {"service": "api"}}],
            ),
            AIMessage(content="all done"),
        ]
    )
    agent = create_agent(
        model,
        [deploy],
        middleware=[
            AskUserQuestionMiddleware(),
            ToolPermissionPolicyMiddleware(
                mode="strict",
                risk_levels={"deploy": "high"},
                default_risk="read",
            ),
        ],
        checkpointer=MemorySaver(),
    )
    cfg = {"configurable": {"thread_id": "demo"}}

    # --- 1. ask_user_question: interrupt -> human answers -> resume -----------
    agent.invoke({"messages": [HumanMessage("deploy the api")]}, config=cfg)
    payload = agent.get_state(cfg).interrupts[0].value
    print("1) question interrupt:", payload["kind"], "->", payload["title"])
    for question in payload["questions"]:
        print("   -", question["id"], ":", question["label"])
    answer = make_interaction_response(
        payload, answers={"env": "staging", "note": "friday release"}
    )
    result = agent.invoke(resume_with_interaction(answer), config=cfg)
    print("   resumed; last message:", result["messages"][-1].content)

    # --- 2. tool permission: strict approval for the high-risk deploy --------
    agent.invoke({"messages": [HumanMessage("now deploy")]}, config=cfg)
    payload = agent.get_state(cfg).interrupts[0].value
    print("2) approval interrupt:", payload["kind"], "-", payload["title"])
    meta = payload["metadata"]
    print(
        "   metadata:", {"tool_name": meta["tool_name"], "risk": meta["risk"], "mode": meta["mode"]}
    )
    approve = make_interaction_response(payload, answers={"decision": "approve"})
    result = agent.invoke(resume_with_interaction(approve), config=cfg)
    print("   resumed; last message:", result["messages"][-1].content)
    print("INTERACTION DEMO OK")


if __name__ == "__main__":
    main()
