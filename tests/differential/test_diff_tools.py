"""Differential scenarios: ``freechain.tools`` vs ``langchain_core.tools``.

AGENTS.md Q92: same scenarios run against both sides; verdicts follow the
three states (SAME / STRICTER / DIFF) and match COMPAT.md §2 registrations
verbatim.  Upstream anchors: langchain-core 1.9.6 (see COMPAT.md
differential-baseline).  When the ``differential`` dependency group is not
installed the whole module skips (Q86): ``uv sync``.

Only the shared ``@tool`` core is compared differentially — the ``Tool``
object shape, tool-node form and error-handling layer are registered DIFF in
COMPAT §2 and are intentionally not ported from LangChain.
"""

from __future__ import annotations

from typing import Annotated, Any, cast

import pytest

pytest.importorskip(
    "langchain_core",
    reason="differential group not installed; run: uv sync",
)

from langchain_core.tools import InjectedToolArg  # noqa: E402
from langchain_core.tools import tool as lc_tool
from langchain_core.utils.function_calling import convert_to_openai_tool  # noqa: E402
from pydantic import BaseModel, ValidationError  # noqa: E402

from freechain.tools import InjectedToolCallId  # noqa: E402
from freechain.tools import tool as fc_tool


def _lc_json_schema(tool_object: Any) -> dict[str, Any]:
    """LangChain types ``args_schema`` as a v1/v2/dict/None union; the anchor
    version always builds a v2 model, so cast at the boundary (the differential
    comparison is about runtime behaviour).
    """
    return cast("type[BaseModel]", tool_object.args_schema).model_json_schema()


@lc_tool
def lc_add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


@fc_tool
def fc_add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


def test_tool_name_description_derivation_match() -> None:
    """SAME (COMPAT §2 @tool row): name derives from the function name and
    description from the docstring, with identical rules on both sides.
    """
    assert lc_add.name == "lc_add"
    assert fc_add.name == "fc_add"
    assert lc_add.description == fc_add.description == "Add two integers."


def test_args_schema_semantics_match() -> None:
    """SAME (COMPAT §2 args-schema row): ``properties`` / ``required`` /
    ``title`` / ``type`` are semantically identical (each ``title`` is the
    function's own name).
    """
    lc_schema = _lc_json_schema(lc_add)
    fc_schema = fc_add.args_schema.model_json_schema()
    assert lc_schema["properties"] == fc_schema["properties"]
    assert lc_schema["required"] == fc_schema["required"]
    assert lc_schema["type"] == fc_schema["type"] == "object"
    assert lc_schema["title"] == "lc_add"
    assert fc_schema["title"] == "fc_add"


def test_args_schema_description_placement_diff_registered() -> None:
    """DIFF (COMPAT §2 args-schema row): LangChain embeds the docstring as the
    args-schema top-level ``description``; freechain does not — the
    description is carried by ``Tool.description`` / the model-visible tool
    schema (equivalent semantics, different placement).
    """
    lc_schema = _lc_json_schema(lc_add)
    fc_schema = fc_add.args_schema.model_json_schema()
    assert lc_schema.get("description") == "Add two integers."
    assert "description" not in fc_schema
    assert fc_add.tool_schema()["function"]["description"] == "Add two integers."


def test_model_visible_tool_schema_shape_match() -> None:
    """SAME (COMPAT §2): the model-visible tool schema envelope
    ``{"type": "function", "function": {name, description, parameters}}`` is
    isomorphic between LangChain's ``convert_to_openai_tool`` and freechain's
    ``Tool.tool_schema()``.
    """
    lc_ts = convert_to_openai_tool(lc_add)
    fc_ts = fc_add.tool_schema()
    assert set(lc_ts) == set(fc_ts) == {"type", "function"}
    assert lc_ts["type"] == fc_ts["type"] == "function"
    assert (
        set(lc_ts["function"])
        == set(fc_ts["function"])
        == {
            "name",
            "description",
            "parameters",
        }
    )
    assert lc_ts["function"]["description"] == fc_ts["function"]["description"]


def test_tool_invoke_returns_raw_result() -> None:
    """SAME (COMPAT §2): ``invoke`` returns the function's raw result, not a
    wrapper object, on both sides.
    """
    assert lc_add.invoke({"a": 1, "b": 2}) == 3
    assert fc_add.invoke({"a": 1, "b": 2}) == 3


def test_invalid_args_raise_validation_error_on_both() -> None:
    """SAME (Q50 / COMPAT §2): invalid arguments raise a pydantic
    ``ValidationError`` on both sides (structured-error conversion to an
    error ``ToolMessage`` happens at the tool-node layer in freechain).
    """
    with pytest.raises(ValidationError):
        lc_add.invoke({"a": "x", "b": 1})
    with pytest.raises(ValidationError):
        fc_add.invoke({"a": "x", "b": 1})


def test_injected_arg_excluded_from_model_visible_schema() -> None:
    """SAME (equivalent, Q52 / COMPAT §2 injection row): injected parameters
    are excluded from the model-visible schema on both sides (LangChain via
    ``InjectedToolArg`` at OpenAI conversion; freechain via ``Injected*``
    markers at schema build time).
    """

    @lc_tool
    def lc_inj(x: int, tid: Annotated[str, InjectedToolArg]) -> str:
        """Doc."""
        return f"{x}:{tid}"

    @fc_tool
    def fc_inj(x: int, tid: Annotated[str, InjectedToolCallId]) -> str:
        """Doc."""
        return f"{x}:{tid}"

    lc_props = convert_to_openai_tool(lc_inj)["function"]["parameters"]["properties"]
    fc_props = fc_inj.tool_schema()["function"]["parameters"]["properties"]
    assert list(lc_props) == list(fc_props) == ["x"]


def test_injected_arg_args_schema_exclusion_diff_registered() -> None:
    """DIFF (COMPAT §2 injection row): LangChain keeps injected parameters in
    ``args_schema`` (exclusion happens only at OpenAI conversion); freechain's
    ``args_schema`` already excludes them (the model-visible schema is the
    single source of truth).
    """

    @lc_tool
    def lc_inj2(x: int, tid: Annotated[str, InjectedToolArg]) -> str:
        """Doc."""
        return f"{x}:{tid}"

    @fc_tool
    def fc_inj2(x: int, tid: Annotated[str, InjectedToolCallId]) -> str:
        """Doc."""
        return f"{x}:{tid}"

    assert "tid" in _lc_json_schema(lc_inj2)["properties"]
    assert "tid" not in fc_inj2.args_schema.model_json_schema()["properties"]
