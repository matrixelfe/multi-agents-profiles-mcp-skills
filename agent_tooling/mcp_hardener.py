"""OpenCode MCP startup hardener and JSON-RPC handshake verifier.

Eliminates cold-boot MCP failures on OpenChamber/OpenCode restarts by:
1. Resolving fragile wrappers (`npx -y`, `.cmd` shims, nested `npm-shim.js`) to direct
   `node.exe` + JS entrypoints (zero shell wrappers, zero npm registry/cache locks).
2. Setting generous startup timeouts (`timeout: 30000` ms) on local MCP servers so
   multi-workspace cold boots never time out under parallel startup load.
3. Never modifying any server's `disabled` flag (100% preserves manual user toggles).
4. Supporting live JSON-RPC `initialize` stdio probes to verify every enabled local MCP.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

DEFAULT_LOCAL_TIMEOUT_MS = 30000

# Pin MCP protocol explicitly for OpenCode V2 so concurrent multi-directory boots never hit
# the server/discover probe race ("connection is serving the 2026-07-28 protocol" / "mcp pool ignored").
DEFAULT_MCP_PROTOCOLS: dict[str, str] = {
    "rust-anything": "2026-07-28",
    "codegraph": "legacy",
    "code-mode": "legacy",
    "computer-use": "legacy",
    "scrapling": "legacy",
    "edge-devtools": "legacy",
    "game-player": "legacy",
    "etw-trace-analyzer": "legacy",
    "cpp": "legacy",
    "pix-mcp": "legacy",
    "github": "legacy",
    "turbo": "legacy",
    "mcp-toolbox": "legacy",
    "rea": "legacy",
}


def _timeout_is_sufficient(cur_timeout: Any, min_ms: int) -> bool:
    if isinstance(cur_timeout, int):
        return cur_timeout >= min_ms
    if isinstance(cur_timeout, dict):
        cat = cur_timeout.get("catalog")
        exe = cur_timeout.get("execution")
        return isinstance(cat, int) and isinstance(exe, int) and cat >= min_ms and exe >= min_ms
    return False


def _norm(path: Path) -> str:
    return str(path).replace("\\", "/")


def _find_node_exe() -> str:
    found = shutil.which("node")
    if found:
        return found.replace("\\", "/")
    win_default = Path("C:/Program Files/nodejs/node.exe")
    if win_default.exists():
        return _norm(win_default)
    return "node"


def _npm_global_modules(home: Path) -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        cand = Path(appdata) / "npm" / "node_modules"
        if cand.exists():
            return cand
    return home / "AppData" / "Roaming" / "npm" / "node_modules"


def resolve_direct_command(
    server_name: str,
    cmd: list[str],
    home: Path | None = None,
    node_exe: str | None = None,
    npm_modules: Path | None = None,
) -> tuple[list[str], str | None]:
    """Resolve a fragile MCP command list to a direct zero-wrapper executable command.

    Returns (new_command, change_reason_or_None).
    """
    if not cmd:
        return cmd, None

    h = home or Path.home()
    node = node_exe or _find_node_exe()
    nm = npm_modules or _npm_global_modules(h)
    first = str(cmd[0]).strip()
    first_lower = first.lower()

    # 1. codegraph: resolve directly to bundled @colbymchenry/codegraph-win32-x64 node.exe + codegraph.js
    if server_name == "codegraph" or first_lower in ("codegraph", "codegraph.cmd", "codegraph.ps1"):
        for base in (
            nm / "@colbymchenry" / "codegraph" / "node_modules" / "@colbymchenry" / "codegraph-win32-x64",
            nm / "@colbymchenry" / "codegraph-win32-x64",
        ):
            cg_node = base / "node.exe"
            cg_entry = base / "lib" / "dist" / "bin" / "codegraph.js"
            if cg_node.exists() and cg_entry.exists():
                norm_node = _norm(cg_node)
                norm_entry = _norm(cg_entry)
                if len(cmd) >= 4 and cmd[0] == norm_node and norm_entry in cmd:
                    return cmd, None
                extra_args = list(cmd[1:]) if len(cmd) > 1 else ["serve", "--mcp"]
                if "--no-telemetry" not in extra_args:
                    extra_args.append("--no-telemetry")
                target = [
                    norm_node,
                    "--liftoff-only",
                    "--disable-warning=ExperimentalWarning",
                    norm_entry,
                    *extra_args,
                ]
                if target != cmd:
                    return target, "direct_codegraph_bundle"
                return cmd, None

    # 2. code-mode: resolve mcp-bridge.cmd -> node.exe @utcp/code-mode-mcp/dist/index.js
    if server_name == "code-mode" or first_lower.endswith("mcp-bridge.cmd"):
        cm_entry = nm / "@utcp" / "code-mode-mcp" / "dist" / "index.js"
        if cm_entry.exists():
            norm_entry = _norm(cm_entry)
            if len(cmd) >= 2 and cmd[0] == node and cmd[1] == norm_entry:
                return cmd, None
            target = [node, norm_entry, *cmd[1:]]
            if target != cmd:
                return target, "direct_code_mode_node"
            return cmd, None

    # 3. edge-devtools: resolve npx -y edge-devtools-mcp -> node.exe edge-devtools-mcp/index.js
    if server_name == "edge-devtools" or (
        first_lower in ("npx", "npx.cmd") and any("edge-devtools-mcp" in str(a).lower() for a in cmd[1:])
    ):
        ed_entry = nm / "edge-devtools-mcp" / "index.js"
        if ed_entry.exists():
            target = [node, _norm(ed_entry)]
            if target != cmd:
                return target, "direct_edge_devtools_node"
            return cmd, None

    return cmd, None


def harden_opencode_mcps(
    home: Path | None = None,
    apply: bool = False,
    timeout_ms: int = DEFAULT_LOCAL_TIMEOUT_MS,
    node_exe: str | None = None,
    npm_modules: Path | None = None,
) -> dict[str, Any]:
    """Audit and optionally harden OpenCode opencode.json local MCP definitions.

    Preserves every server's `disabled` flag untouched.
    """
    h = home or Path.home()
    oc_dir = h / ".config" / "opencode"
    oc_json = oc_dir / "opencode.json"
    oc_jsonc = oc_dir / "opencode.jsonc"

    report: dict[str, Any] = {
        "config_path": str(oc_json),
        "conflicting_jsonc": oc_jsonc.exists(),
        "applied": False,
        "changes": [],
        "servers_checked": 0,
    }
    if not oc_json.exists():
        report["error"] = "opencode.json not found"
        return report

    data = json.loads(oc_json.read_text(encoding="utf-8-sig"))
    servers = (data.get("mcp") or {}).get("servers")
    if not isinstance(servers, dict):
        report["error"] = "mcp.servers not found in opencode.json"
        return report

    for name, cfg in servers.items():
        if not isinstance(cfg, dict):
            continue
        report["servers_checked"] += 1
        if cfg.get("type") != "local":
            continue

        server_changes: list[str] = []
        cmd = cfg.get("command")
        if isinstance(cmd, list) and cmd:
            new_cmd, reason = resolve_direct_command(
                name,
                [str(x) for x in cmd],
                home=h,
                node_exe=node_exe,
                npm_modules=npm_modules,
            )
            if reason and new_cmd != cmd:
                server_changes.append(reason)
                if apply:
                    cfg["command"] = new_cmd

        cur_timeout = cfg.get("timeout")
        if not _timeout_is_sufficient(cur_timeout, timeout_ms):
            server_changes.append(f"timeout:{cur_timeout}->{timeout_ms}")
            if apply:
                cfg["timeout"] = timeout_ms

        desired_proto = DEFAULT_MCP_PROTOCOLS.get(name)
        if desired_proto and cfg.get("protocol") != desired_proto:
            server_changes.append(f"protocol:{cfg.get('protocol')}->{desired_proto}")
            if apply:
                cfg["protocol"] = desired_proto

        if server_changes:
            report["changes"].append(
                {
                    "server": name,
                    "disabled": bool(cfg.get("disabled", False)),
                    "updates": server_changes,
                }
            )

    if apply and report["changes"]:
        tmp_path = oc_json.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp_path, oc_json)
        report["applied"] = True

    return report


def probe_mcp_server(
    name: str,
    cfg: dict[str, Any],
    timeout_sec: float = 10.0,
    cwd: str | None = None,
) -> dict[str, Any]:
    """Run a live JSON-RPC initialize probe against a local stdio MCP server."""
    cmd = cfg.get("command")
    if not isinstance(cmd, list) or not cmd:
        return {"server": name, "ok": False, "error": "missing command"}

    env = os.environ.copy()
    extra_env = cfg.get("environment")
    if isinstance(extra_env, dict):
        for k, v in extra_env.items():
            if isinstance(v, str) and not v.startswith("{file:"):
                env[str(k)] = v

    req = (
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "agent-tooling-probe", "version": "1.0"},
                },
            }
        )
        + "\n"
    )

    t0 = time.perf_counter()
    try:
        proc = subprocess.Popen(
            [str(x) for x in cmd],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            cwd=cwd,
            text=True,
        )
    except Exception as exc:
        return {"server": name, "ok": False, "error": str(exc)}

    line = ""
    try:
        assert proc.stdin is not None and proc.stdout is not None
        proc.stdin.write(req)
        proc.stdin.flush()
        box: list[str] = []

        def _reader() -> None:
            try:
                box.append(proc.stdout.readline())
            except Exception:
                pass

        th = threading.Thread(target=_reader, daemon=True)
        th.start()
        th.join(timeout=timeout_sec)
        line = box[0].strip() if box else ""
    finally:
        try:
            proc.kill()
            proc.wait(timeout=3)
        except Exception:
            pass

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    ok = False
    server_info: Any = None
    if line:
        try:
            parsed = json.loads(line)
            if isinstance(parsed, dict) and isinstance(parsed.get("result"), dict):
                ok = True
                server_info = parsed["result"].get("serverInfo")
        except Exception:
            pass

    return {
        "server": name,
        "ok": ok,
        "elapsed_ms": elapsed_ms,
        "server_info": server_info,
    }


def probe_enabled_local_mcps(home: Path | None = None, timeout_sec: float = 10.0) -> list[dict[str, Any]]:
    """Probe every enabled local MCP server in opencode.json."""
    h = home or Path.home()
    oc_json = h / ".config" / "opencode" / "opencode.json"
    if not oc_json.exists():
        return []
    data = json.loads(oc_json.read_text(encoding="utf-8-sig"))
    servers = (data.get("mcp") or {}).get("servers") or {}
    results: list[dict[str, Any]] = []
    for name, cfg in servers.items():
        if not isinstance(cfg, dict):
            continue
        if cfg.get("disabled", False) or cfg.get("type") != "local":
            continue
        results.append(probe_mcp_server(name, cfg, timeout_sec=timeout_sec))
    return results
