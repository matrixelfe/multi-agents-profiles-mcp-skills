# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- Targeted MCP process-kill guard (`checkUnsafeMcpProcessKill` + `tool.hook("execute.before")`) in `plugins/oac-auto-jit/runtime.mjs` (and deployed `~/.config/opencode/plugins/oac-auto-jit/runtime.mjs`) that blocks blanket `node`/`python` process kills (`Get-Process node | Stop-Process`, `Stop-Process -Name node`, `taskkill /IM node.exe`, `killall`/`pkill`, or direct kills of active MCP servers) while allowing safe targeted PID/port/CommandLine-filtered kills.
- Cross-harness `Safe Process Termination (Protect Active MCPs)` and `Multi-Step Task Checklist (Cross-Harness)` rules in `AGENTS.md` and `~/.agents/AGENTS.md` (synced to all 5 harnesses via `agent-tooling sync-instructions`).
- OpenCode MCP startup hardener `agent_tooling/mcp_hardener.py` + CLI `agent-tooling mcp-harden [--apply] [--probe]` (and unit tests in `tests/test_mcp_hardener.py`) that resolves fragile `npx`/`.cmd`/`npm-shim.js` wrappers (`codegraph`, `code-mode`, `edge-devtools`) to direct `node.exe` + JS entrypoints, applies `timeout: 30000` ms across local MCP servers for cold-boot reliability, never modifies `disabled` flags, and supports live JSON-RPC `initialize` stdio probes.
- Native OpenChamber extension `plugins/openchamber-profiles/` (`oac-profiles`, `@openchamber/sdk@2.10.0`) providing a host-rendered collapsible **Perfiles** Work Status section (`statusSection.source` with Auto-JIT/Manual switch, profile dropdown, Cold Vault skill count, pinned skills, and profile description), a right-rail management panel (`panel/index.html` + `@openchamber/sdk/ui` with pin/unpin and Auto-JIT route tester), and an on-demand local host service (`service/main.ts` / `service/main.js`) synced with `agent-tooling` and `~/.agents/tooling/state/routing-mode.json`.
- Read-only local PMB memory preloader `agent_tooling/pmb_preload.py` (`events.sqlite` `mode=ro`, ~2ms read, ~415 tokens max) integrated into `auto_route_turn()` so both OpenCode/OpenChamber (`oac-auto-jit`) and Antigravity (`agent-tooling-panel`) answer recent and topic-specific memory queries in 1 LLM round instead of 10+ tool calls (~91% total token reduction).
- Persistent routing mode engine `agent_tooling/routing_mode.py` (`~/.agents/tooling/state/routing-mode.json`, default `mode: auto`) with CLI commands `agent-tooling mode get|set|pin|unpin` and `agent-tooling auto-route`.
- Deterministic bilingual (EN/ES) progressive Auto-JIT router (`detect_workspace_signals()` and `auto_route_turn()` in `agent_tooling/resolver/recommend.py`) that keeps trivial/informational turns at 0 injected skills and mixes Cold Vault `SKILL.md` paths across profiles per session without mutating `~/.agents/skills/`.
- OpenCode V2 / OpenChamber plugin `plugins/oac-auto-jit/` (`index.ts`, `runtime.mjs`, `command/profile.md`, `README.md`) with inline `/profile` switching and zero-overhead `[pmb-recall]` trigger for cross-client memory queries.
- Antigravity plugin `plugins/agent-tooling-panel/` combining a `PreInvocation` Auto-JIT + `[pmb-recall]` hook (`scripts/auto-jit-hook.py`) and a native side-pane MCP App (`scripts/panel_server.py`, `ui/src/app.ts`, `ui/build.mjs`, `Profile & Auto-JIT`).
- Control Center HTTP endpoints `GET/POST /api/routing-mode` and `POST /api/auto-route` in `agent_tooling/ui/server.py`.
- Unit test suite `tests/test_auto_jit_routing.py` covering trivial queries, Android + Git repo Auto-JIT mixing, Turn 2 deduplication, pin/unpin, and manual mode.
- Ecosystem findings and operational notes in `docs/AUTO_JIT_AND_ECOSYSTEM_NOTES.md` (SuperMemory removal in favor of `pmb-shared`, `opencode-antigravity-acp` `<message>` title unwrap fix, Codex `notify` constraint, Windows venv & `mcp` v2 notes).
- `English-Only Context, Config & Maintenance Policy` in `AGENTS.md` requiring all model-facing context, global/repo `AGENTS.md`, `.agent-docs/`, `CHANGELOG.md`, system prompts, model-switch notices, configs, skills, and PMB/OpenChamber memory entries to be written and maintained in concise technical English.
- QA test suite `tests/test_english_context_policy.py` verifying English-only enforcement, absence of Spanish boilerplate, and zero secrets across `AGENTS.md` and documentation/memory skills.

### Fixed
- Documented OpenCode/OpenChamber `pmb-shared` remote HTTP transport (`http://127.0.0.1:8765/mcp` under `mcp.servers.pmb-shared` without `timeout`) in `docs/INSTALLATION-NOTES.md` and `templates/mcp-cross-agent.json` to prevent >5s stdio proxy cold-start timeouts and `2026-07-28` probe handshake errors on new sessions, and documented the `core-lean` + 3-MCP lightweight startup baseline (`pmb-shared`, `codegraph`, `code-mode`).
- Resolved OpenCode MCP config conflict by archiving and removing stale `~/.config/opencode/opencode.jsonc` (which was re-enabling `computer-use`, `edge-devtools`, and 229-tool `rea` over `opencode.json`), keeping baseline MCPs (`pmb-shared`, `codegraph`, `code-mode`) enabled in `opencode.json`.
- Added opt-in `_sync_opencode_mcps()` (`sync_mcps=False` by default) to `agent_tooling/profile_switcher.py` so normal profile switches never overwrite `opencode.json`, never override manual OpenChamber MCP toggles, and never trigger OpenCode V2 hot-reload drops; synced `profiles/core-lean.yaml`, `profiles/core.yaml`, and `profiles/web.yaml` with `~/.agents/tooling/profiles/`.
- Fixed `plugins/oac-auto-jit/runtime.mjs` (and deployed copy in `~/.config/opencode/plugins/oac-auto-jit/runtime.mjs`) to deduplicate `contextHook` per user turn (`lastEvaluatedTextBySession`, eliminating repeated PMB re-injection on tool-call steps), resolve `~/.python/Scripts/agent-tooling.exe` directly on Windows, increase CLI timeout to 8000ms, and log error messages on fail-open.
- Expanded `ACTION_INTENT_RE` and added `web_backend_api` signal + `recommended_mcps` in `agent_tooling/resolver/recommend.py` so Spanish web/server debugging prompts in `web` workspaces reliably trigger Auto-JIT skills (`frontend-ui-engineering`, `api-and-interface-design`) and surface baseline/profile MCPs.

### Changed
- Updated `plugins/oac-auto-jit/runtime.mjs` to inject `[auto-jit]` and `[pmb-preload]` as valid `@opencode/ai` `SystemPart` objects (`{ type: "text", text }`) via `ctx.session.hook("context")` (`input.system`), keeping the user's visible chat bubble clean in OpenChamber and ensuring OpenCode delivers the preloaded context to the model.
- Updated `profiles/core-lean.yaml` and `CORE_LEAN_SKILLS` in `agent_tooling/profile_switcher.py` to 8 essential baseline skills (`pmb-memory`, `agent-browser`, `find-skills`, `verification-before-completion`, `systematic-debugging`, `code-review-and-quality`, `project-docs`, `project-changelog`).
- Updated `AGENTS.md` with `agent-tooling mode`, `agent-tooling auto-route`, `core-lean` baseline, and `agent-tooling ui --port 8766` guidance.
- Updated `project-docs`, `project-changelog` (including `skills/custom/` mirrors), and `pmb-memory` skills to require concise technical English and replaced Spanish changelog boilerplate with English.
