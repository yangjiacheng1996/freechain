"""Shell command middleware (M3 follow-up, initiator-directed design).

Implements the two-mode command execution model:

* **short commands** (:meth:`run_command`) block the agent loop inside the
  tool node until the command finishes (with a timeout that kills the process
  and reports partial output);
* **long commands** (:meth:`run_background_command`) start a background
  process and return immediately; the completed output is injected back into
  the message history (replacing the placeholder ``ToolMessage`` in place,
  via the ``add_messages`` same-id reducer) when the agent loop next reaches
  a model call (the idle boundary).

:meth:`wait_background_command` lets the model explicitly block until one
background command finishes.

Safety (Q90): shell execution is a dangerous capability.  Adding this
middleware is the explicit authorization; ``allowed_prefixes`` optionally
restricts commands to an allowlist.  Pair with
:class:`~freechain.agents.middleware.HumanInTheLoopMiddleware` or
:class:`~freechain.agents.middleware.PermissionPolicyMiddleware` for approval
gating when needed (the policy's ``shell_analyzer`` hook classifies commands).
"""

from __future__ import annotations

import subprocess
import threading
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from freechain.messages import ToolMessage
from freechain.tools import Tool, ToolException, ToolRuntime, tool

from .base import AgentMiddleware, Runtime

__all__ = ["ShellToolMiddleware"]


@dataclass
class _BackgroundCommand:
    command_id: str
    command: str
    placeholder: ToolMessage
    thread: threading.Thread = field(repr=False, default=None)  # type: ignore[assignment]
    output: str | None = None
    done: bool = False
    injected: bool = False


class ShellToolMiddleware(AgentMiddleware):
    """Provide short (blocking) and long (background) shell command tools."""

    def __init__(
        self,
        *,
        allowed_prefixes: Sequence[str] | None = None,
        timeout: float = 120.0,
        background_timeout: float = 600.0,
        max_background: int = 16,
    ) -> None:
        if timeout <= 0:
            raise ValueError("timeout must be > 0")
        if background_timeout <= 0:
            raise ValueError("background_timeout must be > 0")
        if max_background <= 0:
            raise ValueError("max_background must be > 0")
        self.allowed_prefixes = tuple(allowed_prefixes) if allowed_prefixes is not None else None
        self.timeout = timeout
        self.background_timeout = background_timeout
        self.max_background = max_background
        self._background: list[_BackgroundCommand] = []
        self._lock = threading.Lock()

        @tool
        def run_command(command: str, timeout: float | None = None) -> str:
            """Run a short shell command and block until it finishes."""
            return self._run_sync(command, self.timeout if timeout is None else timeout)

        @tool
        def run_background_command(
            command: str, runtime: ToolRuntime, timeout: float | None = None
        ) -> ToolMessage:
            """Start a long shell command in the background; returns immediately."""
            return self._start_background(
                command,
                self.background_timeout if timeout is None else timeout,
                runtime,
            )

        @tool
        def wait_background_command(
            command_id: str | None = None,
            timeout: float = 60.0,
            command: str | None = None,
        ) -> str:
            """Block until a background command finishes and return its output."""
            return self._wait(command_id, timeout, command)

        self.tools: tuple[Tool, ...] = (
            run_command,
            run_background_command,
            wait_background_command,
        )

    # -- command execution ---------------------------------------------------

    def _check_allowed(self, command: str) -> None:
        if self.allowed_prefixes is None:
            return
        stripped = command.strip()
        if not any(stripped.startswith(prefix) for prefix in self.allowed_prefixes):
            raise ToolException(
                f"command not allowed: {command!r}; allowed prefixes: {list(self.allowed_prefixes)}"
            )

    def _execute(self, command: str, timeout: float) -> str:
        try:
            proc = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raw = exc.stdout or ""
            partial = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else raw
            note = f"[process timed out after {timeout}s and was killed]"
            return f"{partial}\n{note}".strip()
        text = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode != 0:
            text = f"{text}\n[exit code {proc.returncode}]".strip()
        return text or "(no output)"

    def _run_sync(self, command: str, timeout: float) -> str:
        self._check_allowed(command)
        return self._execute(command, timeout)

    # -- background commands ---------------------------------------------------

    def _start_background(self, command: str, timeout: float, runtime: ToolRuntime) -> ToolMessage:
        self._check_allowed(command)
        with self._lock:
            active = [entry for entry in self._background if not entry.injected]
            if len(active) >= self.max_background:
                raise ToolException(
                    f"too many background commands running (max {self.max_background})"
                )
            command_id = f"bg_{uuid4().hex[:12]}"
            placeholder = ToolMessage(
                content=(
                    f"Background command started (id={command_id}). "
                    "Use wait_background_command to block on it, or wait for the "
                    "result to be inserted automatically."
                ),
                tool_call_id=runtime.tool_call_id or "",
                id=command_id,
            )
            entry = _BackgroundCommand(
                command_id=command_id,
                command=command,
                placeholder=placeholder,
            )
            self._background.append(entry)

        def worker() -> None:
            entry.output = self._execute(command, timeout)
            entry.done = True

        entry.thread = threading.Thread(target=worker, daemon=True)
        entry.thread.start()
        return placeholder

    def _wait(self, command_id: str | None, timeout: float, command: str | None = None) -> str:
        with self._lock:
            if command_id is not None:
                entry = next(
                    (item for item in self._background if item.command_id == command_id),
                    None,
                )
                label = repr(command_id)
            elif command is not None:
                entry = next(
                    (item for item in self._background if item.command.startswith(command)),
                    None,
                )
                label = repr(command)
            else:
                entry = None
                label = "(none provided)"
        if entry is None:
            known = ", ".join(item.command_id for item in self._background) or "(none)"
            raise ToolException(f"unknown background command {label}; known: {known}")
        if timeout > 0:
            entry.thread.join(timeout)
        if entry.done:
            return entry.output or "(no output)"
        return f"Command {command_id} is still running after {timeout}s."

    # -- idle-boundary injection ------------------------------------------------

    def before_model(self, state: Any, runtime: Runtime) -> dict[str, Any] | None:
        """Replace finished background placeholders with their real output."""
        with self._lock:
            pending = [entry for entry in self._background if entry.done and not entry.injected]
            for entry in pending:
                entry.injected = True
        if not pending:
            return None
        messages = [
            ToolMessage(
                content=entry.output or "(no output)",
                tool_call_id=entry.placeholder.tool_call_id,
                id=entry.placeholder.id,
            )
            for entry in pending
        ]
        return {"messages": messages}
