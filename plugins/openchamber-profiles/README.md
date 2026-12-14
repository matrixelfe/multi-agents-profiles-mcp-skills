# `openchamber-profiles` (OpenChamber Native Extension)

Native OpenChamber extension (`@openchamber/sdk@2.10.0`, `id: "oac-profiles"`) that provides a collapsible **Perfiles** block in the Work Status right sidebar and a **Perfiles** right-rail panel backed by `agent-tooling` and `~/.agents/tooling/state/routing-mode.json`.

## Features
- **Native Work Status section (`statusSection.source`):** Drawn directly by OpenChamber (no iframe) with collapsed summary (`Auto-JIT · core-lean (8/360)`), Auto-JIT / Manual segmented switch, profile selector dropdown, active vs Cold Vault skill counts, pinned skills, and profile description.
- **Right-rail panel (`panel/index.html`):** Built with `@openchamber/sdk/ui` for theme-native searchable profile selection, hot skills view, Cold Vault skill pin/unpin, and an Auto-JIT route tester.
- **On-demand host service (`service/main.js`):** Fast local filesystem reads (`<2 ms`) for status polling; invokes `agent-tooling mode set|pin|unpin` and `agent-tooling auto-route` only on user action. Automatically stops after 10 idle minutes.
- **Update-safe:** Installed as a standard OpenChamber extension outside the app binary, preserving state across OpenChamber upgrades.

## Install in OpenChamber
1. Copy this folder to `~/openchamber-extensions/oac-profiles` (built `panel/main.js` and `service/main.js` are committed and ready to run).
2. In OpenChamber, open **Settings → Extensions → Add folder** and select `~/openchamber-extensions/oac-profiles`, or open:
   `openchamber://extensions/install?path=<URL-encoded-path>`

## Rebuild (after editing TypeScript sources)
```powershell
npm install
.\node_modules\.bin\esbuild.cmd panel/main.ts --bundle --format=iife --platform=browser --target=es2022 --minify --outfile=panel/main.js
.\node_modules\.bin\esbuild.cmd service/main.ts --bundle --format=esm --platform=node --target=node22 --outfile=service/main.js
```
