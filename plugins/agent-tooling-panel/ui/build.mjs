import { buildSync } from "esbuild";
import { writeFileSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const res = buildSync({
  entryPoints: [resolve(__dirname, "src/app.ts")],
  bundle: true,
  format: "iife",
  minify: true,
  write: false,
});

const js = res.outputFiles[0].text;
const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Profile &amp; Auto-JIT</title>
<style>
  :root { color-scheme: light dark; }
  * { box-sizing: border-box; }
  body {
    margin: 0; padding: 14px;
    background: var(--color-background-primary, #121216);
    color: var(--color-text-primary, #e6e6eb);
    font-family: var(--font-sans, system-ui, -apple-system, sans-serif);
    font-size: 13px; line-height: 1.45;
  }
  .header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; }
  .title { font-weight: 600; font-size: 14px; }
  .badges { display: flex; gap: 6px; }
  .badge {
    padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600;
    background: var(--color-background-secondary, #1e1e26);
    border: 1px solid var(--color-border-primary, #323240);
  }
  .card {
    background: var(--color-background-secondary, #1a1a22);
    border: 1px solid var(--color-border-primary, #2c2c38);
    border-radius: 8px; padding: 10px 12px; margin-bottom: 10px;
  }
  .label { font-size: 11px; text-transform: uppercase; letter-spacing: .04em; color: var(--color-text-secondary, #9a9aa8); margin-bottom: 6px; }
  .row { display: flex; gap: 6px; align-items: center; }
  button, select, input {
    background: var(--color-background-tertiary, #242430);
    color: var(--color-text-primary, #e6e6eb);
    border: 1px solid var(--color-border-primary, #383848);
    border-radius: 6px; padding: 6px 10px; font-size: 12px; font-family: inherit;
  }
  button { cursor: pointer; font-weight: 500; }
  button.active {
    background: var(--color-background-info, #2563eb);
    border-color: var(--color-border-info, #3b82f6);
    color: #fff;
  }
  input, select { flex: 1; min-width: 0; }
  .chips { display: flex; flex-wrap: wrap; gap: 5px; }
  .chip {
    font-size: 11px; padding: 2px 7px; border-radius: 5px;
    background: var(--color-background-tertiary, #262634);
    border: 1px solid var(--color-border-secondary, #343446);
  }
  .chip.pin { cursor: pointer; border-color: var(--color-border-info, #3b82f6); }
  .muted { color: var(--color-text-secondary, #8e8e9e); font-size: 12px; }
  pre {
    margin: 8px 0 0; padding: 8px; border-radius: 6px; font-size: 11px;
    background: var(--color-background-primary, #101014);
    border: 1px solid var(--color-border-primary, #2c2c38);
    overflow-x: auto; max-height: 180px;
  }
  #status { font-size: 11px; margin-top: 6px; color: var(--color-text-secondary, #8e8e9e); }
</style>
</head>
<body>
  <div class="header">
    <div class="title">Profile &amp; Auto-JIT</div>
    <div class="badges">
      <span id="badge-mode" class="badge">AUTO-JIT</span>
      <span id="badge-count" class="badge">8 / 360 skills</span>
    </div>
  </div>

  <div class="card">
    <div class="label">Routing Mode</div>
    <div class="row" style="margin-bottom:8px;">
      <button id="btn-auto" style="flex:1">Auto-JIT (Recommended)</button>
      <button id="btn-manual" style="flex:1">Manual Profile</button>
    </div>
    <div class="row">
      <select id="profile-select"></select>
      <button id="btn-apply-profile">Apply</button>
    </div>
  </div>

  <div class="card">
    <div class="label">Active Baseline Skills (~/.agents/skills)</div>
    <div id="active-skills" class="chips"></div>
  </div>

  <div class="card">
    <div class="label">Pinned Cold Vault Skills (Auto-JIT)</div>
    <div id="pinned-skills" class="chips" style="margin-bottom:8px;"></div>
    <div class="row">
      <input id="pin-input" placeholder="e.g. conventional-commits" />
      <button id="btn-pin">Pin</button>
    </div>
  </div>

  <div class="card">
    <div class="label">Test Auto-JIT Router</div>
    <div class="row">
      <input id="test-input" placeholder="Type a prompt to preview injected skills..." />
      <button id="btn-test">Test</button>
    </div>
    <pre id="test-output">Ready to test.</pre>
  </div>

  <div id="status">Initializing...</div>
  <script>${js}</script>
</body>
</html>`;

writeFileSync(resolve(__dirname, "panel.html"), html, "utf8");
console.log("Built panel.html:", html.length, "bytes");
