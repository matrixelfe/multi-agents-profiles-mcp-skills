"""Unit tests for OpenCode MCP startup hardener."""
from __future__ import annotations

import json
from pathlib import Path

from agent_tooling.mcp_hardener import DEFAULT_LOCAL_TIMEOUT_MS, harden_opencode_mcps


def test_harden_opencode_mcps_resolves_wrappers_and_preserves_disabled(tmp_path: Path):
    oc_dir = tmp_path / ".config" / "opencode"
    oc_dir.mkdir(parents=True)
    oc_json = oc_dir / "opencode.json"

    nm = tmp_path / "npm_modules"
    # Seed fake direct entrypoints
    cg_dir = nm / "@colbymchenry" / "codegraph" / "node_modules" / "@colbymchenry" / "codegraph-win32-x64"
    (cg_dir / "lib" / "dist" / "bin").mkdir(parents=True)
    (cg_dir / "node.exe").write_text("", encoding="utf-8")
    (cg_dir / "lib" / "dist" / "bin" / "codegraph.js").write_text("", encoding="utf-8")

    cm_dir = nm / "@utcp" / "code-mode-mcp" / "dist"
    cm_dir.mkdir(parents=True)
    (cm_dir / "index.js").write_text("", encoding="utf-8")

    ed_dir = nm / "edge-devtools-mcp"
    ed_dir.mkdir(parents=True)
    (ed_dir / "index.js").write_text("", encoding="utf-8")

    oc_json.write_text(
        json.dumps(
            {
                "mcp": {
                    "servers": {
                        "codegraph": {"type": "local", "command": ["codegraph", "serve", "--mcp"], "disabled": False},
                        "code-mode": {"type": "local", "command": ["C:\\Users\\x\\mcp-bridge.cmd"], "disabled": False},
                        "edge-devtools": {"type": "local", "command": ["npx", "-y", "edge-devtools-mcp"], "disabled": True},
                        "rea": {"type": "local", "command": ["node.exe", "rea.mjs", "mcp"], "disabled": False},
                        "pmb-shared": {"type": "remote", "url": "http://127.0.0.1:8765/mcp", "disabled": False},
                    }
                }
            }
        ),
        encoding="utf-8",
    )

    # Dry run must not write
    dry = harden_opencode_mcps(home=tmp_path, apply=False, node_exe="C:/nodejs/node.exe", npm_modules=nm)
    assert dry["applied"] is False
    assert len(dry["changes"]) == 4

    # Apply writes direct entrypoints + 30s timeout and preserves disabled flags
    res = harden_opencode_mcps(home=tmp_path, apply=True, node_exe="C:/nodejs/node.exe", npm_modules=nm)
    assert res["applied"] is True

    updated = json.loads(oc_json.read_text(encoding="utf-8"))
    servers = updated["mcp"]["servers"]

    assert servers["codegraph"]["disabled"] is False
    assert servers["codegraph"]["timeout"] == DEFAULT_LOCAL_TIMEOUT_MS
    assert servers["codegraph"]["protocol"] == "legacy"
    assert servers["codegraph"]["command"][0].endswith("codegraph-win32-x64/node.exe")
    assert "--liftoff-only" in servers["codegraph"]["command"]

    assert servers["code-mode"]["disabled"] is False
    assert servers["code-mode"]["protocol"] == "legacy"
    assert servers["code-mode"]["command"][0] == "C:/nodejs/node.exe"
    assert servers["code-mode"]["command"][1].endswith("@utcp/code-mode-mcp/dist/index.js")

    assert servers["edge-devtools"]["disabled"] is True  # preserved!
    assert servers["edge-devtools"]["protocol"] == "legacy"
    assert servers["edge-devtools"]["command"][0] == "C:/nodejs/node.exe"
    assert servers["edge-devtools"]["command"][1].endswith("edge-devtools-mcp/index.js")

    assert servers["rea"]["timeout"] == DEFAULT_LOCAL_TIMEOUT_MS
    assert servers["rea"]["protocol"] == "legacy"
    assert "timeout" not in servers["pmb-shared"]

    # Idempotent second run
    res2 = harden_opencode_mcps(home=tmp_path, apply=True, node_exe="C:/nodejs/node.exe", npm_modules=nm)
    assert res2["applied"] is False
    assert res2["changes"] == []


def test_harden_preserves_v2_dict_timeout_and_pins_rust_anything_protocol(tmp_path: Path):
    oc_dir = tmp_path / ".config" / "opencode"
    oc_dir.mkdir(parents=True)
    oc_json = oc_dir / "opencode.json"
    oc_json.write_text(
        json.dumps(
            {
                "mcp": {
                    "servers": {
                        "rust-anything": {
                            "type": "local",
                            "command": ["rust-anything.exe", "mcp"],
                            "timeout": {"catalog": 30000, "execution": 30000},
                            "disabled": True,
                        }
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    res = harden_opencode_mcps(home=tmp_path, apply=True)
    assert res["applied"] is True
    updated = json.loads(oc_json.read_text(encoding="utf-8"))
    srv = updated["mcp"]["servers"]["rust-anything"]
    assert srv["timeout"] == {"catalog": 30000, "execution": 30000}
    assert srv["protocol"] == "2026-07-28"
    assert srv["disabled"] is True
