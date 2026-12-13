"""Antigravity PreInvocation hook for progressive Auto-JIT skill routing.

Contract (strict protojson):
- Fires only on invocationNum == 0 (once per user turn, never after tool calls).
- Deduplicates injected skills per conversationId in artifactDirectoryPath/scratch/.auto_jit_state.json.
- Outputs strict PreInvocationHookResult: {"injectSteps": [...], "terminationBehavior": ""} or {}.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

MEMORY_QUERY_RE = re.compile(
    r"\b(últim[oa]\s+trabajo|ultimo\s+trabajo|qué\s+hicimos|que\s+hicimos|recuerdas|memoria|pmb|"
    r"otra\s+sesi[oó]n|en\s+qu[eé]\s+quedamos|historial|antigravity|codex|openchamber|"
    r"last\s+work|what\s+did\s+we\s+do|remember|previous\s+session|cross[- ]client)\b",
    re.I,
)


def _load_state(path: Path) -> dict[str, list[str]]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_state(path: Path, data: dict[str, list[str]]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass


def main() -> None:
    raw = sys.stdin.read()
    if not raw.strip():
        print("{}")
        return
    try:
        payload = json.loads(raw)
    except Exception:
        print("{}")
        return

    # Gate strictly on invocationNum == 0 so we only run once per user turn
    if int(payload.get("invocationNum", 0)) != 0:
        print("{}")
        return

    task = str(payload.get("lastUserInput") or "").strip()
    if not task:
        print("{}")
        return

    conv_id = str(payload.get("conversationId") or "default")
    ws_paths = payload.get("workspacePaths") or []
    workspace = payload.get("cwd") or (ws_paths[0] if ws_paths else None)
    art_dir = payload.get("artifactDirectoryPath")
    state_file = (
        Path(art_dir) / "scratch" / ".auto_jit_state.json"
        if art_dir
        else Path.home() / ".agents" / "tooling" / "state" / ".agy_auto_jit_state.json"
    )

    state = _load_state(state_file)
    already = list(state.get(conv_id, []))

    try:
        from agent_tooling.resolver.recommend import auto_route_turn

        res = auto_route_turn(
            task=task[:2000],
            workspace=workspace,
            client_target="antigravity:app",
            agent_id="antigravity",
            max_skills=4,
            already_injected=already,
        )
    except Exception:
        print("{}")
        return

    skills = res.get("inject_skills") or []
    prompt_block = str(res.get("prompt_block") or "").strip()
    blocks: list[str] = []
    if skills and prompt_block:
        for s in skills:
            name = s.get("name")
            if name and name not in already:
                already.append(name)
        state[conv_id] = already
        _save_state(state_file, state)
        blocks.append(prompt_block)

    if MEMORY_QUERY_RE.search(task):
        blocks.append(
            "[pmb-recall] The user is asking about prior/cross-client work or memory. "
            "Query `pmb-shared` (`recall` / `session_brief`) first to include cross-client activity."
        )

    if not blocks:
        print("{}")
        return

    out = {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": "\n\n".join(blocks),
                }
            }
        ],
        "terminationBehavior": "",
    }
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
