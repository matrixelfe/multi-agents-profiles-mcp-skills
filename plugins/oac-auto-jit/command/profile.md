---
description: Show or switch the agent-tooling routing mode (auto vs manual profile) and pinned JIT skills
---

Check or update the active skill routing profile using `agent-tooling mode`.

Usage examples:
- `/profile` or `/profile status` -> run `agent-tooling mode get`
- `/profile auto` -> run `agent-tooling mode set auto` (keeps `core-lean` minimal baseline + progressive Auto-JIT)
- `/profile core-lean` / `/profile android` / `/profile web` / `/profile core` -> run `agent-tooling mode set <profile>`
- `/profile pin <skill>` / `/profile unpin <skill>` -> pin or unpin a Cold Vault skill

If the `oac.auto-jit` plugin already executed the command and appended `[auto-jit] /profile executed successfully`, report the returned state concisely. Otherwise, run the corresponding `agent-tooling mode ...` command via shell and report the result.

User arguments: $ARGUMENTS
