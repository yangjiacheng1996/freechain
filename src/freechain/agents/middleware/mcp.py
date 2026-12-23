"""Native MCP tool adapter (AGENTS.md Q48 / Q57 / Q82 / Q84, M3 P5).

Connects explicitly configured MCP servers to freechain's minimal :class:`Tool`
contract without an MCP SDK dependency (zero vendor SDKs, Q65):

* :class:`McpClient` speaks JSON-RPC 2.0 (``initialize`` / ``tools/list`` /
  ``tools/call``) over a duck-typed :class:`McpTransport`;
* :class:`StdioTransport` talks to a subprocess lazily (started only on the
  first explicit request — no import/construct-time process or network, Q57);
* :class:`HttpMcpTransport` posts JSON-RPC to an explicit URL using ``httpx``
  (accepts JSON or SSE responses; no request until an explicit method call);
* :class:`MCPToolAdapter` converts the server's tool list into freechain
  ``Tool`` objects (JSON Schema -> Pydantic argument model), caches lazily and
  supports explicit ``refresh()``.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Protocol

import httpx
from pydantic import BaseModel, ConfigDict, Field, create_model

from freechain.tools import Tool, ToolException

__all__ = [
    "HttpMcpTransport",
    "MCPToolAdapter",
    "McpClient",
    "McpError",
    "McpTransport",
    "McpTransportError",
    "StdioTransport",
]


class McpError(Exception):
    """JSON-RPC / MCP protocol or transport error."""

    def __init__(
        self,
        message: str,
        *,
        code: int | None = None,
        data: Any | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.data = data


class McpTransportError(McpError):
    """Transport-level failure (process/HTTP/connection)."""


class McpTransport(Protocol):
    """Minimal JSON-RPC transport contract used by :class:`McpClient`."""

    def request(
        self, method: str, params: Mapping[str, Any] | None, request_id: int
    ) -> Mapping[str, Any]: ...


def _jsonable(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, Mapping):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def _format_mcp_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if not isinstance(content, Sequence) or isinstance(content, (str, bytes)):
        return json.dumps(content, ensure_ascii=False, default=str)
    parts: list[str] = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, Mapping):
            block_type = block.get("type")
            if block_type == "text":
                parts.append(str(block.get("text", "")))
            elif block_type in ("image", "audio"):
                mime = block.get("mimeType", block_type)
                parts.append(f"[{block_type}: {mime}]")
            else:
                parts.append(json.dumps(block, ensure_ascii=False, default=str))
        else:
            parts.append(str(block))
    return "\n".join(part for part in parts if part)


class McpClient:
    """JSON-RPC MCP client with lazy initialization."""

    def __init__(
        self,
        transport: McpTransport,
        *,
        protocol_version: str = "2025-03-26",
        client_info: Mapping[str, str] | None = None,
    ) -> None:
        self._transport = transport
        self.protocol_version = protocol_version
        if client_info is None:
            from freechain import __version__ as _fc_version

            client_info = {"name": "freechain", "version": _fc_version}
        self.client_info = dict(client_info)
        self._next_id = 0
        self._initialized = False
        self.server_info: Any = None

    @property
    def initialized(self) -> bool:
        return self._initialized

    def _send_request(self, method: str, params: Mapping[str, Any] | None = None) -> Any:
        self._next_id += 1
        request_id = self._next_id
        response = self._transport.request(method, params, request_id)
        if not isinstance(response, Mapping):
            raise McpError(f"invalid JSON-RPC response for {method}: {response!r}")
        if "error" in response and response["error"] is not None:
            error = response["error"]
            if isinstance(error, Mapping):
                raise McpError(
                    str(error.get("message", "MCP error")),
                    code=error.get("code") if isinstance(error.get("code"), int) else None,
                    data=error.get("data"),
                )
            raise McpError(str(error))
        return response.get("result")

    def _notify(self, method: str, params: Mapping[str, Any] | None = None) -> None:
        notify = getattr(self._transport, "notify", None)
        if callable(notify):
            notify(method, params)

    def initialize(self) -> Any:
        result = self._send_request(
            "initialize",
            {
                "protocolVersion": self.protocol_version,
                "capabilities": {},
                "clientInfo": self.client_info,
            },
        )
        self._notify("notifications/initialized", {})
        self.server_info = result
        self._initialized = True
        return result

    def _request(self, method: str, params: Mapping[str, Any] | None = None) -> Any:
        if not self._initialized:
            self.initialize()
        return self._send_request(method, params)

    def list_tools(self) -> list[dict[str, Any]]:
        tools: list[dict[str, Any]] = []
        cursor: str | None = None
        while True:
            params: dict[str, Any] = {}
            if cursor is not None:
                params["cursor"] = cursor
            result = self._request("tools/list", params)
            if not isinstance(result, Mapping):
                raise McpError(f"invalid tools/list result: {result!r}")
            page = result.get("tools", [])
            if not isinstance(page, list):
                raise McpError(f"invalid tools/list 'tools' field: {page!r}")
            tools.extend(item for item in page if isinstance(item, dict))
            next_cursor = result.get("nextCursor")
            if not isinstance(next_cursor, str) or not next_cursor:
                break
            cursor = next_cursor
        return tools

    def call_tool(self, name: str, arguments: Mapping[str, Any] | None = None) -> str:
        result = self._request(
            "tools/call",
            {"name": name, "arguments": _jsonable(dict(arguments or {}))},
        )
        if not isinstance(result, Mapping):
            raise McpError(f"invalid tools/call result for {name}: {result!r}")
        text = _format_mcp_content(result.get("content", []))
        if result.get("isError"):
            raise ToolException(text or f"MCP tool '{name}' returned an error")
        return text

    def close(self) -> None:
        close = getattr(self._transport, "close", None)
        if callable(close):
            close()
        self._initialized = False


class StdioTransport:
    """MCP stdio transport (newline-delimited JSON-RPC over a subprocess)."""

    def __init__(
        self,
        command: str | Sequence[str],
        args: Sequence[str] = (),
        *,
        cwd: str | None = None,
        env: Mapping[str, str] | None = None,
    ) -> None:
        command_parts = [command, *args] if isinstance(command, str) else [*command, *args]
        if not command_parts:
            raise ValueError("StdioTransport requires a command")
        self.command = command_parts
        self.cwd = cwd
        self.env = dict(env) if env is not None else None
        self._process: subprocess.Popen[str] | None = None

    @property
    def running(self) -> bool:
        """True while the subprocess is alive (lazy: False before first request)."""
        return self._process is not None and self._process.poll() is None

    def _start(self) -> subprocess.Popen[str]:
        if self._process is None or self._process.poll() is not None:
            try:
                self._process = subprocess.Popen(
                    self.command,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    cwd=self.cwd,
                    env=self.env,
                    bufsize=1,
                )
            except OSError as exc:
                raise McpTransportError(f"failed to start MCP stdio server: {exc}") from exc
        return self._process

    def _write(self, message: Mapping[str, Any]) -> None:
        process = self._start()
        assert process.stdin is not None
        try:
            process.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
            process.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            raise McpTransportError(f"MCP stdio server stdin closed: {exc}") from exc

    def _read_response(self, request_id: int) -> Mapping[str, Any]:
        process = self._start()
        assert process.stdout is not None
        while True:
            line = process.stdout.readline()
            if not line:
                detail = ""
                if process.stderr is not None:
                    try:
                        detail = process.stderr.read().strip()
                    except OSError:
                        detail = ""
                suffix = f": {detail}" if detail else ""
                raise McpTransportError(f"MCP stdio server closed stdout{suffix}")
            stripped = line.strip()
            if not stripped:
                continue
            try:
                payload = json.loads(stripped)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, Mapping) and payload.get("id") == request_id:
                return payload

    def request(
        self, method: str, params: Mapping[str, Any] | None, request_id: int
    ) -> Mapping[str, Any]:
        self._write(
            {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": method,
                "params": dict(params or {}),
            }
        )
        return self._read_response(request_id)

    def notify(self, method: str, params: Mapping[str, Any] | None = None) -> None:
        self._write(
            {
                "jsonrpc": "2.0",
                "method": method,
                "params": dict(params or {}),
            }
        )

    def close(self) -> None:
        process = self._process
        self._process = None
        if process is None:
            return
        try:
            if process.stdin is not None:
                process.stdin.close()
        except OSError:
            pass
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)
        for stream in (process.stdout, process.stderr):
            try:
                if stream is not None:
                    stream.close()
            except OSError:
                pass


class HttpMcpTransport:
    """MCP Streamable-HTTP-like transport (JSON or SSE response bodies)."""

    def __init__(
        self,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        timeout: float = 30.0,
        http_transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not url.startswith(("http://", "https://")):
            raise ValueError("HttpMcpTransport url must start with http:// or https://")
        self.url = url
        self.headers = dict(headers or {})
        self.timeout = timeout
        self._http_transport = http_transport
        self._client: httpx.Client | None = None

    def _get_client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(
                timeout=self.timeout,
                headers={
                    "Accept": "application/json, text/event-stream",
                    **self.headers,
                },
                transport=self._http_transport,
            )
        return self._client

    @staticmethod
    def _parse_sse(text: str) -> Mapping[str, Any]:
        data_lines: list[str] = []
        for line in text.splitlines():
            if line.startswith("data:"):
                data_lines.append(line[5:].strip())
        payload_text = "\n".join(data_lines) if data_lines else text
        for candidate in (payload_text, *data_lines):
            try:
                payload = json.loads(candidate)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, Mapping):
                return payload
        raise McpTransportError(f"could not parse SSE response: {text[:200]!r}")

    def _post(self, body: Mapping[str, Any]) -> httpx.Response:
        try:
            response = self._get_client().post(self.url, json=body)
        except httpx.HTTPError as exc:
            raise McpTransportError(f"MCP HTTP request failed: {exc}") from exc
        if response.status_code >= 400:
            raise McpTransportError(
                f"MCP HTTP {response.status_code}: {response.text[:200]}",
                code=response.status_code,
            )
        return response

    def request(
        self, method: str, params: Mapping[str, Any] | None, request_id: int
    ) -> Mapping[str, Any]:
        response = self._post(
            {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": method,
                "params": dict(params or {}),
            }
        )
        content_type = response.headers.get("content-type", "")
        if "text/event-stream" in content_type:
            return self._parse_sse(response.text)
        try:
            payload = response.json()
        except ValueError as exc:
            raise McpTransportError(f"invalid JSON response: {response.text[:200]}") from exc
        if not isinstance(payload, Mapping):
            raise McpTransportError(f"invalid JSON-RPC response: {payload!r}")
        return payload

    def notify(self, method: str, params: Mapping[str, Any] | None = None) -> None:
        self._post(
            {
                "jsonrpc": "2.0",
                "method": method,
                "params": dict(params or {}),
            }
        )

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None


def _sanitize_identifier(name: str) -> str:
    cleaned = re.sub(r"[^0-9a-zA-Z_]", "_", name)
    if not cleaned or cleaned[0].isdigit():
        cleaned = f"mcp_{cleaned}"
    return cleaned


def _json_schema_type(schema: Mapping[str, Any], name: str) -> Any:
    enum = schema.get("enum")
    if isinstance(enum, list) and enum:
        from typing import Literal

        try:
            return Literal[tuple(enum)]
        except TypeError:  # pragma: no cover - defensive
            return Any
    for union_key in ("anyOf", "oneOf"):
        options = schema.get(union_key)
        if isinstance(options, list) and options:
            non_null = [
                option
                for option in options
                if isinstance(option, Mapping) and option.get("type") != "null"
            ]
            if non_null:
                return _json_schema_type(non_null[0], name)
            return Any
    schema_type = schema.get("type")
    if isinstance(schema_type, list):
        non_null_types = [item for item in schema_type if item != "null"]
        schema_type = non_null_types[0] if non_null_types else None
    if schema_type == "string":
        return str
    if schema_type == "integer":
        return int
    if schema_type == "number":
        return float
    if schema_type == "boolean":
        return bool
    if schema_type == "array":
        items = schema.get("items")
        item_type = _json_schema_type(items, f"{name}Item") if isinstance(items, Mapping) else Any
        return list[item_type]  # type: ignore[valid-type]
    if schema_type == "object":
        return _model_from_object_schema(f"{name}Value", schema)
    return Any


def _model_from_object_schema(name: str, schema: Mapping[str, Any]) -> type[BaseModel]:
    properties = schema.get("properties")
    if not isinstance(properties, Mapping) or not properties:
        return create_model(
            _sanitize_identifier(name),
            __config__=ConfigDict(extra="forbid"),
        )
    required_raw = schema.get("required")
    required = (
        {item for item in required_raw if isinstance(item, str)}
        if isinstance(required_raw, list)
        else set()
    )
    fields: dict[str, Any] = {}
    for prop_name, prop_schema in properties.items():
        if not isinstance(prop_name, str):
            continue
        sub_schema = prop_schema if isinstance(prop_schema, Mapping) else {}
        annotation = _json_schema_type(sub_schema, f"{name}_{prop_name}")
        description = sub_schema.get("description")
        kwargs: dict[str, Any] = {}
        if isinstance(description, str):
            kwargs["description"] = description
        if prop_name in required:
            fields[prop_name] = (annotation, Field(..., **kwargs))
        elif "default" in sub_schema:
            fields[prop_name] = (annotation, Field(sub_schema["default"], **kwargs))
        else:
            fields[prop_name] = (annotation | None, Field(None, **kwargs))
    return create_model(
        _sanitize_identifier(name),
        __config__=ConfigDict(extra="forbid"),
        **fields,
    )


class MCPToolAdapter:
    """Convert MCP server tools into freechain :class:`Tool` objects."""

    def __init__(
        self,
        client: McpClient | None = None,
        *,
        transport: McpTransport | None = None,
        name_prefix: str = "",
        protocol_version: str = "2025-03-26",
        client_info: Mapping[str, str] | None = None,
    ) -> None:
        if client is not None and transport is not None:
            raise ValueError("pass either client or transport, not both")
        if client is None:
            if transport is None:
                raise ValueError("MCPToolAdapter requires a client or transport")
            client = McpClient(
                transport,
                protocol_version=protocol_version,
                client_info=client_info,
            )
        self.client = client
        self.name_prefix = name_prefix
        self._tools: list[Tool] | None = None

    def _build_tools(self, infos: Sequence[Mapping[str, Any]]) -> list[Tool]:
        tools: list[Tool] = []
        seen: set[str] = set()
        for info in infos:
            if not isinstance(info, Mapping):
                raise McpError(f"invalid MCP tool entry: {info!r}")
            raw_name = info.get("name")
            if not isinstance(raw_name, str) or not raw_name:
                raise McpError(f"MCP tool is missing a valid name: {info!r}")
            full_name = f"{self.name_prefix}{raw_name}"
            if full_name in seen:
                raise ValueError(f"duplicate MCP tool name {full_name!r}")
            seen.add(full_name)
            description = info.get("description")
            if not isinstance(description, str) or not description:
                description = f"MCP tool {raw_name}"
            input_schema = info.get("inputSchema")
            if not isinstance(input_schema, Mapping):
                input_schema = {"type": "object", "properties": {}}
            args_model = _model_from_object_schema(
                f"{_sanitize_identifier(full_name)}Args", input_schema
            )

            def make_caller(mcp_name: str) -> Callable[..., str]:
                def call(**kwargs: Any) -> str:
                    return self.client.call_tool(mcp_name, kwargs)

                return call

            tools.append(
                Tool(
                    make_caller(raw_name),
                    name=full_name,
                    description=description,
                    args_schema=args_model,
                )
            )
        return tools

    def tools(self, *, refresh: bool = False) -> list[Tool]:
        """Return converted MCP tools, lazily listing/initializing on first use."""
        if self._tools is None or refresh:
            self._tools = self._build_tools(self.client.list_tools())
        return list(self._tools)

    def refresh(self) -> list[Tool]:
        """Re-fetch the server's tool list and rebuild the tool objects."""
        return self.tools(refresh=True)

    def close(self) -> None:
        self.client.close()
