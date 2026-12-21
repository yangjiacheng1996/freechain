"""Differential scenarios: ``freechain.chat_models`` contract vs
``langchain_core.language_models``.

AGENTS.md Q92: same scenarios run against both sides; verdicts follow the
three states (SAME / STRICTER / DIFF) and match COMPAT.md §3 registrations
verbatim.  Upstream anchors: langchain-core 1.9.6 (see COMPAT.md
differential-baseline).  When the ``differential`` dependency group is not
installed the whole module skips (Q86): ``uv sync``.

The comparison is at the behavioural-contract level (invoke / ainvoke /
stream, ``AIMessage`` / ``AIMessageChunk`` results); LangChain's callback /
cache / serialization machinery is out of scope (COMPAT §3, DIFF-minimal).
"""

from __future__ import annotations

import pytest

pytest.importorskip(
    "langchain_core",
    reason="differential group not installed; run: uv sync",
)

import anyio  # noqa: E402
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel  # noqa: E402
from langchain_core.messages import AIMessage as LCAIMessage  # noqa: E402
from langchain_core.messages import AIMessageChunk as LCAIMessageChunk
from langchain_core.messages import HumanMessage as LCHumanMessage
from langchain_core.tools import tool as lc_tool  # noqa: E402

from freechain.chat_models import FakeChatModel  # noqa: E402
from freechain.messages import AIMessage as FCAIMessage  # noqa: E402
from freechain.messages import AIMessageChunk as FCAIMessageChunk
from freechain.messages import HumanMessage as FCHumanMessage
from freechain.tools import tool as fc_tool  # noqa: E402


def test_fake_model_invoke_contract_match() -> None:
    """SAME (COMPAT §3 invoke row, behavioural anchor): a scripted response
    yields an ``AIMessage`` with ``type == "ai"`` and identical content on
    both sides.
    """
    lc_model = GenericFakeChatModel(messages=iter([LCAIMessage(content="answer")]))
    fc_model = FakeChatModel([FCAIMessage(content="answer")])

    lc_out = lc_model.invoke([LCHumanMessage("hi")])
    fc_out = fc_model.invoke([FCHumanMessage("hi")])

    assert lc_out.type == fc_out.type == "ai"
    assert lc_out.content == fc_out.content == "answer"


def test_async_invoke_contract_match() -> None:
    """SAME (COMPAT §3 ainvoke row): the async entry point returns an
    ``AIMessage`` with identical content on both sides.
    """

    async def run() -> tuple[object, object]:
        lc_model = GenericFakeChatModel(messages=iter([LCAIMessage(content="async")]))
        fc_model = FakeChatModel([FCAIMessage(content="async")])
        lc_out = await lc_model.ainvoke([LCHumanMessage("hi")])
        fc_out = await fc_model.ainvoke([FCHumanMessage("hi")])
        return lc_out.content, fc_out.content

    assert anyio.run(run) == ("async", "async")


def test_fake_model_stream_contract_match() -> None:
    """SAME (COMPAT §3 stream row, behavioural anchor): ``stream`` yields
    ``AIMessageChunk`` fragments on both sides whose concatenated content
    matches.
    """
    lc_model = GenericFakeChatModel(messages=iter([LCAIMessage(content="abc")]))
    fc_model = FakeChatModel([FCAIMessage(content="abc")])

    lc_chunks = list(lc_model.stream([LCHumanMessage("hi")]))
    fc_chunks = list(fc_model.stream([FCHumanMessage("hi")]))

    assert lc_chunks and fc_chunks
    assert all(isinstance(c, LCAIMessageChunk) for c in lc_chunks)
    assert all(isinstance(c, FCAIMessageChunk) for c in fc_chunks)
    assert "".join(str(c.content) for c in lc_chunks) == "abc"
    assert "".join(str(c.content) for c in fc_chunks) == "abc"


def test_bind_tools_default_diff_registered() -> None:
    """DIFF (COMPAT §3 bind_tools row): LangChain's base / generic fake
    requires adapters to implement ``bind_tools`` (raises
    ``NotImplementedError``, verified against the anchor version); freechain's
    ``BaseChatModel.bind_tools`` provides a generic default wrapper
    (``BoundChatModel``) forwarding the OpenAI-style tool schemas.
    """

    @lc_tool
    def lc_probe(x: int) -> int:
        """Doc."""
        return x

    @fc_tool
    def fc_probe(x: int) -> int:
        """Doc."""
        return x

    lc_model = GenericFakeChatModel(messages=iter([LCAIMessage(content="x")]))
    with pytest.raises(NotImplementedError):
        lc_model.bind_tools([lc_probe])

    fc_model = FakeChatModel([FCAIMessage(content="y")])
    bound = fc_model.bind_tools([fc_probe])
    out = bound.invoke([FCHumanMessage("hi")])
    assert out.content == "y"
    assert "tools" in fc_model.calls[0]["kwargs"]
