# `oac-auto-jit` (OpenCode V2 / OpenChamber Plugin)

Progressive Auto-JIT skill router, inline `/profile` switcher, and zero-overhead `[pmb-recall]` trigger for OpenCode V2 and OpenChamber.

## Features
- **Zero Overhead on Trivial Turns:** Informational queries and greetings inject 0 extra skills and 0 prompt tokens.
- **Progressive Cold Vault JIT:** Calls `agent-tooling auto-route` per turn (0 LLM calls, deduplicated per session) and appends compact `SKILL.md` paths from `~/.agents/catalog/skills/` without mutating global `~/.agents/skills/`.
- **Inline `/profile` Command:** Supports `/profile`, `/profile auto`, `/profile core-lean`, `/profile android`, `/profile pin <skill>`, and `/profile unpin <skill>`.
- **Smart `[pmb-recall]` Trigger:** When a user asks about prior or cross-client work (Antigravity, Codex, OpenChamber, memory, recent work), instructs the agent to query `pmb-shared` (`recall` / `session_brief`) first rather than relying solely on `context-mode`.

## Installation
Copy `index.ts` and `runtime.mjs` into `~/.config/opencode/plugins/oac-auto-jit/`, and `command/profile.md` into `~/.config/opencode/command/profile.md`. OpenCode V2 auto-loads local plugins from `~/.config/opencode/plugins/`.
