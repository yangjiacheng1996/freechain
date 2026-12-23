"""Generate the per-feature SVG illustrations used by the README (zero deps).

Usage::

    uv run python docs/assets/gen_feature_svgs.py

Writes ``docs/assets/features/<slug>.svg`` for every feature in ``SPEC``.
Style: dark card, colored pipeline boxes, one-line note — deliberately simple
so the README stays readable and the assets stay maintainable.
"""

from __future__ import annotations

from pathlib import Path

OUT_DIR = Path(__file__).parent / "features"

GROUP_COLORS = {
    "core": "#2563eb",
    "middleware": "#d97706",
    "harness": "#059669",
    "provider": "#7c3aed",
}

# (slug, group, title, boxes, note)
SPEC: list[tuple[str, str, str, list[str], str]] = [
    (
        "01_messages",
        "core",
        "Messages & reducers",
        ["System/Human/AI/Tool", "add_messages", "State"],
        "same-id append / replace / remove; content_blocks round-trip",
    ),
    (
        "02_tools",
        "core",
        "Tool system",
        ["@tool function", "schema validate", "Tool Node", "ToolMessage"],
        "errors become error ToolMessages the model can react to",
    ),
    (
        "03_models",
        "core",
        "Model contract",
        ["BaseChatModel", "provider adapter", "AIMessage"],
        "FakeChatModel replays offline; unified error family",
    ),
    (
        "04_structured_output",
        "core",
        "Structured output",
        ["messages", "json_schema/json_object/tool_calling", "validated instance"],
        "auto strategy from model profile; streaming supported",
    ),
    (
        "05_streaming",
        "core",
        "Streaming",
        ["model.stream", "AIMessageChunk deltas", "aggregate", "AIMessage"],
        "tool_call_chunks aggregated by index/id",
    ),
    (
        "06_agents",
        "core",
        "create_agent & ReAct loop",
        ["create_agent", "model", "tools", "Goal", "END"],
        "tool_calls loop until final answer; mandatory Goal review",
    ),
    (
        "07_goal",
        "core",
        "Mandatory Goal review",
        ["idle boundary", "evidence review", "continue / done / blocked"],
        "continuation injected on continue; max_rounds guard",
    ),
    (
        "08_middleware",
        "middleware",
        "Middleware dual-track",
        ["node track before/after", "wrap track", "deterministic order"],
        "wrap-only middleware costs zero graph nodes",
    ),
    (
        "09_persistence",
        "core",
        "Persistence & history",
        ["invoke", "checkpoint", "resume / time-travel"],
        "MemorySaver / SqliteSaver via freegraph",
    ),
    (
        "10_retry_fallback",
        "middleware",
        "Retry & fallback",
        ["call", "failure", "retry backoff / fallback model"],
        "transient model errors retried; backup model on hard failure",
    ),
    (
        "11_call_limits",
        "middleware",
        "Call limits",
        ["count calls", "limit hit", "end / error / continue"],
        "model & tool call bounds prevent runaway loops",
    ),
    (
        "12_context",
        "middleware",
        "Summarization & context editing",
        ["history", "trigger", "summary / cleared outputs"],
        "compress old context; clear stale tool results",
    ),
    (
        "13_hitl",
        "middleware",
        "HITL approval",
        ["gated tool call", "interrupt payload", "approve/edit/reject", "resume"],
        "freegraph interrupt + Command(resume=); checkpointer required",
    ),
    (
        "14_pii",
        "middleware",
        "PII redaction",
        ["text", "detect", "redact / mask / hash / block"],
        "input, output and tool-result boundaries",
    ),
    (
        "15_todo",
        "harness",
        "Todo planning",
        ["write_todos", "todos state", "progress visibility"],
        "parallel write_todos calls rejected in one turn",
    ),
    (
        "16_tool_search",
        "harness",
        "Tool search & selection",
        ["tool catalog", "BM25 / LLM select", "lazy bind"],
        "only searched tools get bound to the model",
    ),
    (
        "17_subagent",
        "harness",
        "Subagents",
        ["main agent", "task tool", "isolated subagent", "result"],
        "fresh message state; own model/tools/middleware",
    ),
    (
        "18_skills",
        "harness",
        "Skills",
        ["skills dir", "SKILL.md scan", "load_skill", "instructions"],
        "progressive disclosure; hot reload on edit",
    ),
    (
        "19_filesystem",
        "harness",
        "Filesystem & search",
        ["root_path scope", "read/write/edit/ls", "glob / grep"],
        "symlink-escaped paths rejected; ripgrep with Python fallback",
    ),
    (
        "20_memory",
        "harness",
        "Long-term memory",
        ["freegraph Store", "memory tools", "cross-session"],
        "namespace key-value via ToolRuntime.store",
    ),
    (
        "21_shell",
        "harness",
        "Shell commands",
        ["run_command blocks", "background + wait", "ToolMessage backfill"],
        "allowed_prefixes allowlist; idle-boundary result injection",
    ),
    (
        "22_mcp",
        "provider",
        "MCP adapter",
        ["MCP server", "JSON-RPC stdio/HTTP", "Tool contract"],
        "zero MCP SDK; lazy initialize; tools()/refresh()",
    ),
    (
        "23_providers",
        "provider",
        "OpenAI-compatible provider",
        ["init_chat_model", "presets / registry", "HTTP adapter"],
        "zero vendor SDK; explicit credentials; SSE streaming",
    ),
    (
        "24_harness_factory",
        "harness",
        "Harness factory",
        ["create_harness_agent", "todo+fs+search+…", "one compiled graph"],
        "optional pre-assembly; core create_agent unchanged",
    ),
]


def _esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def svg_for(group: str, title: str, boxes: list[str], note: str) -> str:
    color = GROUP_COLORS[group]
    width = 780
    box_h = 46
    height = 150 if note else 120
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Segoe UI, Helvetica, Arial, sans-serif">',
        f'<rect width="{width}" height="{height}" rx="10" fill="#0d1117"/>',
        f'<text x="18" y="30" fill="#e6edf3" font-size="16" font-weight="600">{_esc(title)}</text>',
    ]
    count = len(boxes)
    gap = 26
    box_w = min(170, (width - 40 - gap * (count - 1)) / count)
    x = 20.0
    y = 52.0
    for index, label in enumerate(boxes):
        parts.append(
            f'<rect x="{x:.0f}" y="{y:.0f}" width="{box_w:.0f}" height="{box_h}" rx="9" '
            f'fill="none" stroke="{color}" stroke-width="1.6"/>'
        )
        parts.append(
            f'<text x="{x + box_w / 2:.0f}" y="{y + box_h / 2 + 4:.0f}" fill="#e6edf3" '
            f'font-size="12" text-anchor="middle">{_esc(label)}</text>'
        )
        if index < count - 1:
            arrow_start = x + box_w
            arrow_end = arrow_start + gap
            mid_y = y + box_h / 2
            parts.append(
                f'<line x1="{arrow_start:.0f}" y1="{mid_y:.0f}" x2="{arrow_end - 7:.0f}" '
                f'y2="{mid_y:.0f}" stroke="{color}" stroke-width="1.6"/>'
            )
            parts.append(
                f'<polygon points="{arrow_end - 7:.0f},{mid_y - 4:.0f} '
                f'{arrow_end - 7:.0f},{mid_y + 4:.0f} {arrow_end:.0f},{mid_y:.0f}" fill="{color}"/>'
            )
        x += box_w + gap
    if note:
        parts.append(
            f'<text x="20" y="{y + box_h + 32}" fill="#8b949e" font-size="12">{_esc(note)}</text>'
        )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for slug, group, title, boxes, note in SPEC:
        path = OUT_DIR / f"{slug}.svg"
        path.write_text(svg_for(group, title, boxes, note), encoding="utf-8")
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
