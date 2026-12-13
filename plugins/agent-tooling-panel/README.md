# `agent-tooling-panel` (Antigravity Plugin: MCP App + PreInvocation Hook)

Combines a native Antigravity side-pane UI (`Profile & Auto-JIT`) with a deterministic `PreInvocation` Auto-JIT and `[pmb-recall]` hook.

## Components
- `scripts/auto-jit-hook.py`: Strict `PreInvocationHookResult` hook gated on `invocationNum == 0` with per-conversation deduplication under `artifactDirectoryPath/scratch/.auto_jit_state.json`.
- `scripts/panel_server.py`: `mcp` v2 (`MCPServer`) server exposing `open_profile_panel` (`aux_pane` + `global` entrypoints) and app-only tools (`app_get_state`, `app_set_mode`, `app_pin_skill`, `app_unpin_skill`, `app_test_route`).
- `ui/`: Self-contained MCP App source (`src/app.ts` + `build.mjs`) bundled with `@modelcontextprotocol/ext-apps` and `esbuild` into `ui/panel.html`.

## Build & Install
1. Copy this folder to `~/.gemini/config/plugins/agent-tooling-panel/`.
2. Build the single-file UI:
   ```bash
   cd ~/.gemini/config/plugins/agent-tooling-panel/ui
   npm install
   node build.mjs
   ```
3. **Windows Python Venv Note:** If your default `PATH` resolves a bare Python without `agent_tooling` and `mcp` v2 installed, point `hooks.json` and `mcp_config.json` to your venv executable (for example `C:/Users/<user>/.python/Scripts/python.exe`).
