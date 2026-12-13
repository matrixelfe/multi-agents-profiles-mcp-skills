"""Antigravity MCP App server for Profile & Auto-JIT Control Panel.

Provides:
- ui://agent-tooling/panel.html (self-contained MCP App HTML)
- open_profile_panel (aux_pane + global entrypoints titled 'Profile & Auto-JIT')
- App-only tools: app_get_state, app_set_mode, app_pin_skill, app_unpin_skill, app_test_route
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, TextContent

from agent_tooling.resolver.recommend import auto_route_turn
from agent_tooling.routing_mode import get_routing_mode, pin_skill, set_routing_mode, unpin_skill

APP_URI = "ui://agent-tooling/panel.html"
PANEL_HTML_PATH = Path(__file__).resolve().parent.parent / "ui" / "panel.html"

PANE_META = {
    "ui": {"resourceUri": APP_URI},
    "com.google.antigravity/ui": {
        "entrypoints": [
            {"type": "aux_pane", "title": "Profile & Auto-JIT"},
            {"type": "global", "title": "Profile & Auto-JIT"},
        ]
    },
}
APP_ONLY_META = {"ui": {"visibility": ["app"]}}

mcp = MCPServer("agent-tooling-panel")


def _active_skills_list() -> list[str]:
    hot_dir = Path.home() / ".agents" / "skills"
    if not hot_dir.exists():
        return []
    return sorted(d.name for d in hot_dir.iterdir() if d.is_dir())


def _full_state() -> dict[str, Any]:
    state = get_routing_mode()
    state["active_skills"] = _active_skills_list()
    return state


@mcp.resource(
    APP_URI,
    name="Profile & Auto-JIT Panel",
    mime_type="text/html;profile=mcp-app",
    meta={"ui": {"prefersBorder": False}},
)
def panel_html() -> str:
    if PANEL_HTML_PATH.exists():
        return PANEL_HTML_PATH.read_text(encoding="utf-8")
    return "<html><body><p>panel.html not built yet.</p></body></html>"


@mcp.tool(name="open_profile_panel", title="Profile & Auto-JIT", meta=PANE_META)
def open_profile_panel() -> CallToolResult:
    """Open the Profile & Auto-JIT control panel in the side pane."""
    state = _full_state()
    ap = state.get("active_profile_state", {})
    summary = (
        f"Routing mode: {state.get('mode')} | "
        f"Active profile: {ap.get('active_profile')} ({ap.get('active_skills_count')} skills) | "
        f"Pinned JIT: {', '.join(state.get('pinned_skills') or []) or 'none'}"
    )
    return CallToolResult(
        content=[TextContent(type="text", text=summary)],
        structured_content=state,
    )


@mcp.tool(name="app_get_state", meta=APP_ONLY_META)
def app_get_state() -> CallToolResult:
    state = _full_state()
    return CallToolResult(
        content=[TextContent(type="text", text="ok")],
        structured_content=state,
    )


@mcp.tool(name="app_set_mode", meta=APP_ONLY_META)
def app_set_mode(mode: str = "auto", profile: str | None = None) -> CallToolResult:
    set_routing_mode(mode=mode, profile=profile)
    state = _full_state()
    return CallToolResult(
        content=[TextContent(type="text", text=f"mode={state.get('mode')}")],
        structured_content=state,
    )


@mcp.tool(name="app_pin_skill", meta=APP_ONLY_META)
def app_pin_skill(skill: str) -> CallToolResult:
    pin_skill(skill)
    state = _full_state()
    return CallToolResult(
        content=[TextContent(type="text", text=f"pinned={skill}")],
        structured_content=state,
    )


@mcp.tool(name="app_unpin_skill", meta=APP_ONLY_META)
def app_unpin_skill(skill: str) -> CallToolResult:
    unpin_skill(skill)
    state = _full_state()
    return CallToolResult(
        content=[TextContent(type="text", text=f"unpinned={skill}")],
        structured_content=state,
    )


@mcp.tool(name="app_test_route", meta=APP_ONLY_META)
def app_test_route(task: str, workspace: str | None = None) -> CallToolResult:
    res = auto_route_turn(
        task=task,
        workspace=workspace or None,
        client_target="antigravity:app",
        agent_id="antigravity",
    )
    return CallToolResult(
        content=[TextContent(type="text", text="ok")],
        structured_content=res,
    )


if __name__ == "__main__":
    mcp.run()
