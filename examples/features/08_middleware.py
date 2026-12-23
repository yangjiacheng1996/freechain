"""Feature demo 08: middleware dual-track & node cost (offline)."""

from __future__ import annotations

from _common import banner, done

from freechain.agents import AgentMiddleware, ModelRequest, create_agent
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage


class Recorder(AgentMiddleware):
    def __init__(self) -> None:
        self.events: list[str] = []

    def before_model(self, state, runtime):  # type: ignore[no-untyped-def]
        self.events.append("before_model")
        return None

    def wrap_model_call(self, request: ModelRequest, handler):  # type: ignore[no-untyped-def]
        self.events.append("wrap_in")
        response = handler(request)
        self.events.append("wrap_out")
        return response


class WrapOnly(AgentMiddleware):
    def wrap_model_call(self, request: ModelRequest, handler):  # type: ignore[no-untyped-def]
        return handler(request)


def main() -> None:
    banner("middleware: hook order + wrap-only costs zero nodes")
    recorder = Recorder()
    model = FakeChatModel([AIMessage(content="ok")])
    create_agent(model, middleware=[recorder]).invoke({"messages": [HumanMessage("hi")]})
    print(f"  hook order: {recorder.events}")

    base = {n.id for n in create_agent(FakeChatModel([AIMessage(content="x")])).get_graph().nodes}
    wrap_nodes = {
        n.id
        for n in create_agent(FakeChatModel([AIMessage(content="x")]), middleware=[WrapOnly()])
        .get_graph()
        .nodes
    }
    node_nodes = {
        n.id
        for n in create_agent(FakeChatModel([AIMessage(content="x")]), middleware=[Recorder()])
        .get_graph()
        .nodes
    }
    print(f"  wrap-only extra nodes: {sorted(wrap_nodes - base)}")
    print(f"  node-track extra nodes: {sorted(node_nodes - base)}")
    assert wrap_nodes == base
    done("08_middleware")


if __name__ == "__main__":
    main()
