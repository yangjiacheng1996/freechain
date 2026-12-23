"""Zero-egress gate (AGENTS.md Q68 / Q90 / Q93): observe-only socket monitor.

Q93 requires a socket-monitoring fixture that **observes but does not block**
(with call-stack attribution), complemented by the static scans in
``tests/test_source_policy.py``.  Two phases must open zero sockets and
perform zero DNS lookups:

1. **Import phase** — a fresh subprocess imports every freechain module under
   a tracing socket layer (in-process imports already happened during
   collection, so the import phase must be re-checked out-of-process);
2. **Non-call phase** — constructing tools / schemas, validating messages,
   compiling an agent and running a fully offline agent turn (fake model)
   never touches the network.

Only explicit model / tool API calls may reach the network (Q68); this gate
pins the other half of the contract: everything else stays silent.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import traceback
from collections.abc import Iterator
from typing import Any

import pytest

from freechain.agents import create_agent
from freechain.chat_models import FakeChatModel, OpenAIChatModel, init_chat_model
from freechain.messages import AIMessage, HumanMessage, message_from_dict, message_to_dict
from freechain.tools import tool

#: Subprocess preamble: install the tracing socket layer *before* importing
#: freechain, import every subpackage, then report any recorded event.
_IMPORT_PHASE_SCRIPT = r"""
import socket as _socket
import sys as _sys
import traceback as _tb

_events = []
_real_create_connection = _socket.create_connection
_real_getaddrinfo = _socket.getaddrinfo


class _TracedSocket(_socket.socket):
    def __init__(self, *args, **kwargs):
        _events.append(("socket.socket", _tb.format_stack()[-5:]))
        super().__init__(*args, **kwargs)


def _traced_create_connection(*args, **kwargs):
    _events.append(("socket.create_connection", _tb.format_stack()[-5:]))
    return _real_create_connection(*args, **kwargs)


def _traced_getaddrinfo(*args, **kwargs):
    _events.append(("socket.getaddrinfo", _tb.format_stack()[-5:]))
    return _real_getaddrinfo(*args, **kwargs)


_socket.socket = _TracedSocket
_socket.create_connection = _traced_create_connection
_socket.getaddrinfo = _traced_getaddrinfo

import freechain
import freechain.agents
import freechain.chat_models
import freechain.messages
import freechain.persistence
import freechain.tools

if _events:
    print("EGRESS DETECTED:", _events, file=_sys.stderr)
    _sys.exit(1)
print("IMPORT-PHASE CLEAN")
"""


def test_import_phase_opens_no_sockets() -> None:
    """Q68 / Q90: importing freechain (all subpackages) performs no egress."""
    result = subprocess.run(
        [sys.executable, "-c", _IMPORT_PHASE_SCRIPT],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "IMPORT-PHASE CLEAN" in result.stdout


@pytest.fixture()
def socket_monitor(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[tuple[str, list[str]]]]:
    """Observe-only socket monitor with call-stack attribution (Q93).

    Replaces ``socket.socket`` / ``create_connection`` / ``getaddrinfo`` with
    pass-through tracers: nothing is blocked, every event is recorded with a
    stack slice for attribution, and monkeypatch restores the originals.
    """
    events: list[tuple[str, list[str]]] = []

    class TracedSocket(socket.socket):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            events.append(("socket.socket", traceback.format_stack()[-6:-1]))
            super().__init__(*args, **kwargs)

    real_create_connection = socket.create_connection
    real_getaddrinfo = socket.getaddrinfo

    def traced_create_connection(*args: Any, **kwargs: Any) -> Any:
        events.append(("socket.create_connection", traceback.format_stack()[-6:-1]))
        return real_create_connection(*args, **kwargs)

    def traced_getaddrinfo(*args: Any, **kwargs: Any) -> Any:
        events.append(("socket.getaddrinfo", traceback.format_stack()[-6:-1]))
        return real_getaddrinfo(*args, **kwargs)

    monkeypatch.setattr(socket, "socket", TracedSocket)
    monkeypatch.setattr(socket, "create_connection", traced_create_connection)
    monkeypatch.setattr(socket, "getaddrinfo", traced_getaddrinfo)
    yield events


def test_non_call_phases_open_no_sockets(socket_monitor: list[tuple[str, list[str]]]) -> None:
    """Q68: tool / schema construction, message validation and a full offline
    agent turn (fake model, compiled graph, middleware, Goal, memory) are
    silent — only explicit real-model / real-tool API calls may egress.
    """

    @tool
    def add(a: int, b: int) -> int:
        """Add two integers."""
        return a + b

    # tool schema construction + validation + offline invocation
    assert add.tool_schema()["function"]["name"] == "add"
    assert add.invoke({"a": 1, "b": 2}) == 3

    # message validation / serialisation round trip
    restored = message_from_dict(message_to_dict(HumanMessage("hi")))
    assert isinstance(restored, HumanMessage)
    assert restored.content == "hi"

    # adapter construction must not perform any I/O either (Q68)
    adapter = OpenAIChatModel(
        "offline-build-check",
        api_key="sk-not-used",
        base_url="https://api.example.invalid/v1",
    )
    assert adapter.model_name == "offline-build-check"
    preset_model = init_chat_model("openai:gpt-4o", api_key="sk-not-used")
    assert preset_model.model_name == "gpt-4o"

    # agent compilation + full offline run
    model = FakeChatModel([AIMessage(content="offline ok")])
    agent = create_agent(model, [add])
    result = agent.invoke({"messages": [HumanMessage("go")]})
    assert result["messages"][-1].content == "offline ok"

    assert socket_monitor == [], f"unexpected socket activity: {socket_monitor}"
