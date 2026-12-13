# Progressive Auto-JIT Routing, Visual Controls & Ecosystem Findings (2026-12-13)

## 1. Architecture Overview
To keep Turn 1 of new chats clean while still activating specialized Cold Vault skills (`~/.agents/catalog/skills/`) on implementation turns, the ecosystem uses a 3-layer design:

1. **Minimal Global Baseline (`core-lean`):**
   - Exposes 8 essential skills in `~/.agents/skills/`: `pmb-memory`, `agent-browser`, `find-skills`, `verification-before-completion`, `systematic-debugging`, `code-review-and-quality`, `project-docs`, `project-changelog`.
   - Reduces OpenChamber's visible skill index from 65 (when stuck on `web` with 52 shared skills) down to 21 (8 shared + 13 OpenCode internal skills).
2. **Deterministic Progressive Auto-JIT (`mode: auto`):**
   - State stored at `~/.agents/tooling/state/routing-mode.json` (`mode: auto | manual`, `baseline_profile`, `manual_profile`, `pinned_skills`), managed via `agent-tooling mode`.
   - `agent-tooling auto-route` inspects shallow workspace markers (`.git`, `build.gradle`, `AndroidManifest.xml`, `package.json`, `pyproject.toml`, `CMakeLists.txt`) + bilingual (EN/ES) action-intent signals with **0 LLM calls**.
   - **Trivial / informational protection:** greetings and read-only informational questions inject **0 skills** (`prompt_block == ""`).
   - **Cross-profile mixing without global mutation:** injects only 1–4 missing Cold Vault `SKILL.md` paths per turn/session (deduplicated per session), leaving `~/.agents/skills/` untouched for parallel chats.
3. **Visual Controls & Quick Commands:**
   - **Google Antigravity:** Native side-pane MCP App (`plugins/agent-tooling-panel/`, titled `Profile & Auto-JIT`, `aux_pane` + `global` entrypoints) + `PreInvocation` hook (`invocationNum == 0`).
   - **OpenCode V2 / OpenChamber:** Local plugin `plugins/oac-auto-jit/` + `/profile` slash command (`/profile`, `/profile auto`, `/profile android`, `/profile pin <skill>`).
   - **Control Center Web UI:** `GET/POST /api/routing-mode` and `POST /api/auto-route` in `agent_tooling/ui/server.py` (launch with `agent-tooling ui --port 8766` when `pmb-shared` occupies `8765`).

## 2. Additional Ecosystem Findings & Fixes (2026-12-13)
- **SuperMemory Deprecated in Favor of PMB (`pmb-shared`):**
  - Removed `opencode-supermemory` and `supermemory_recall` from `~/.config/opencode/opencode.json` (backup saved) and archived `~/.config/opencode/supermemory.json`.
  - Verified `pmb doctor` (`13 ok, 0 warn, 0 fail`) with `pmb-shared` serving workspace `personal` at `http://127.0.0.1:8765/mcp` across Antigravity, OpenChamber/OpenCode, and Codex.
- **Cross-Client Memory Preload (`[pmb-preload]` — Option A):**
  - Observed that OpenChamber agents with `context-mode` enabled ran up to 10 exploratory tool calls (`ctx_resume`, `ctx_batch`, `ctx_search`, scripts) before reaching `pmb-shared.session_brief`, consuming `226,860` total tokens (`27,180` uncached) across 11 LLM rounds for a single memory question.
  - Added `agent_tooling/pmb_preload.py` reading `~/.pmb/workspaces/<ws>/events.sqlite` in read-only mode (`mode=ro`, ~2ms) and wired it into `auto_route_turn()` across both OpenCode/OpenChamber (`input.system` via `ctx.session.hook("context")`, invisible in user bubbles) and Antigravity (`PreInvocation`).
  - Silent (0 tokens, 0 disk reads) on trivial greetings and non-memory coding turns; injects ~415 tokens of preloaded shared PMB memory on recent/topic memory queries, cutting memory turns from ~11 LLM rounds (~226k tokens, 28s) down to 1 round (~20.5k cached, ~415 new tokens, ~3s).
- **Codex `notify` Hook Observation:**
  - Codex (`~/.codex/config.toml`) connects to `pmb-shared` (`PMB_WORKSPACE = "personal"`). Its single `notify` hook slot is currently bound to `codex-computer-use.exe`; left intact to avoid breaking Computer Use in Codex.
- **OpenCode `opencode-antigravity-acp` Session Title Bug Fix:**
  - OpenCode V2 wraps title-generation prompts as `Here is the first message of the conversation:\n<message>\n...\n</message>`.
  - Fixed `summarizeTitleFromMessages()` in `~/.config/opencode/plugin-packages/opencode-antigravity-acp/src/index.ts` by adding `unwrapTitlePromptText()` to unwrap `<message>...</message>` and strip any `[auto-jit]` or `@project-docs` suffix before truncating.
- **Windows Python Venv & `mcp` v2 Compatibility Notes:**
  - On Windows, `hooks.json` and `mcp_config.json` should reference the exact venv Python executable (e.g. `C:/Users/<user>/.python/Scripts/python.exe`) if `PATH` resolves a bare Python without `agent_tooling` / `mcp`.
  - Under `mcp` v2 (`MCPServer`), `CallToolResult` uses `structured_content=` (snake_case) which serializes as `structuredContent`.
- **Stateless Token Baseline Observation:**
  - Even with 0 injected skills on trivial greetings, OpenCode resends the static system prompt + enabled MCP tool schemas on each turn (~19k tokens with `computer-use` + `edge-devtools` + `pmb-shared` enabled), though prompt caching serves ~98.9% from cache (~212 uncached tokens/turn). Disabling unused MCPs in OpenChamber's sidebar lowers the static floor further.
