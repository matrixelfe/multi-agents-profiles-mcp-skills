"""Persistent routing mode state (Auto vs Manual profile + pinned JIT skills).

Single source of truth stored at ~/.agents/tooling/state/routing-mode.json,
shared across CLI, OpenCode/OpenChamber plugin, Antigravity MCP App, and Control Center UI.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agent_tooling.profile_switcher import get_active_profile_state, switch_active_profile


VALID_MODES = ("auto", "manual")


def _state_path(home: Path | None = None) -> Path:
    h = home or Path.home()
    return h / ".agents" / "tooling" / "state" / "routing-mode.json"


def list_available_profiles(home: Path | None = None) -> list[str]:
    h = home or Path.home()
    profiles_dir = h / ".agents" / "tooling" / "profiles"
    if not profiles_dir.exists():
        return ["core-lean", "core"]
    names = sorted(p.stem for p in profiles_dir.glob("*.yaml"))
    return names


def get_routing_mode(home: Path | None = None) -> dict[str, Any]:
    h = home or Path.home()
    path = _state_path(h)
    active = get_active_profile_state(h)
    default_state: dict[str, Any] = {
        "mode": "auto",
        "baseline_profile": "core-lean",
        "manual_profile": active.get("active_profile", "core-lean"),
        "pinned_skills": [],
        "updated_at": None,
    }
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(loaded, dict):
                default_state.update(loaded)
        except Exception:
            pass
    if default_state.get("mode") not in VALID_MODES:
        default_state["mode"] = "auto"
    if not isinstance(default_state.get("pinned_skills"), list):
        default_state["pinned_skills"] = []
    default_state["active_profile_state"] = active
    default_state["available_profiles"] = list_available_profiles(h)
    return default_state


def _save_state(data: dict[str, Any], home: Path | None = None) -> dict[str, Any]:
    h = home or Path.home()
    path = _state_path(h)
    path.parent.mkdir(parents=True, exist_ok=True)
    persist = {
        "mode": data.get("mode", "auto"),
        "baseline_profile": data.get("baseline_profile", "core-lean"),
        "manual_profile": data.get("manual_profile", "core-lean"),
        "pinned_skills": sorted(set(str(s).strip() for s in data.get("pinned_skills", []) if str(s).strip())),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    path.write_text(json.dumps(persist, indent=2) + "\n", encoding="utf-8")
    return get_routing_mode(h)


def set_routing_mode(
    mode: str,
    profile: str | None = None,
    home: Path | None = None,
    apply_profile_switch: bool = True,
) -> dict[str, Any]:
    h = home or Path.home()
    m = (mode or "auto").strip().lower()
    if m not in VALID_MODES:
        # Allow shorthand like set_routing_mode("android") -> manual + android
        avail = list_available_profiles(h) + ["all"]
        if m in avail:
            profile = m
            m = "manual"
        else:
            raise ValueError(f"Invalid mode '{mode}'. Use 'auto', 'manual', or a valid profile name.")

    state = get_routing_mode(h)
    state["mode"] = m

    if m == "auto":
        baseline = profile or state.get("baseline_profile") or "core-lean"
        state["baseline_profile"] = baseline
        if apply_profile_switch:
            active_now = state.get("active_profile_state", {}).get("active_profile")
            if active_now != baseline:
                switch_active_profile(baseline, home=h)
    else:
        target = profile or state.get("manual_profile") or "core-lean"
        state["manual_profile"] = target
        if apply_profile_switch:
            switch_active_profile(target, home=h)

    return _save_state(state, home=h)


def pin_skill(skill_name: str, home: Path | None = None) -> dict[str, Any]:
    h = home or Path.home()
    name = (skill_name or "").strip()
    if not name:
        raise ValueError("skill_name is required")
    state = get_routing_mode(h)
    pinned = list(state.get("pinned_skills", []))
    if name not in pinned:
        pinned.append(name)
    state["pinned_skills"] = pinned
    return _save_state(state, home=h)


def unpin_skill(skill_name: str, home: Path | None = None) -> dict[str, Any]:
    h = home or Path.home()
    name = (skill_name or "").strip()
    state = get_routing_mode(h)
    state["pinned_skills"] = [s for s in state.get("pinned_skills", []) if s != name]
    return _save_state(state, home=h)
