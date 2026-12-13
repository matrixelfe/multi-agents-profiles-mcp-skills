import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from "@modelcontextprotocol/ext-apps";

type RoutingState = {
  mode: "auto" | "manual";
  baseline_profile: string;
  manual_profile: string;
  pinned_skills: string[];
  available_profiles: string[];
  active_skills: string[];
  active_profile_state: {
    active_profile: string;
    active_skills_count: number;
    catalog_skills_count: number;
  };
};

const app = new App({ name: "Profile & Auto-JIT", version: "1.0.0" }, {});
let currentState: RoutingState | null = null;

function el<T extends HTMLElement>(id: string): T {
  return document.getElementById(id) as T;
}

function setStatus(msg: string, isError = false) {
  const s = el<HTMLDivElement>("status");
  s.textContent = msg;
  s.style.color = isError
    ? "var(--color-text-danger, #ef4444)"
    : "var(--color-text-secondary, #888)";
}

function render(state: RoutingState | null) {
  if (!state) return;
  currentState = state;

  const isAuto = state.mode === "auto";
  el<HTMLButtonElement>("btn-auto").classList.toggle("active", isAuto);
  el<HTMLButtonElement>("btn-manual").classList.toggle("active", !isAuto);

  const select = el<HTMLSelectElement>("profile-select");
  const profiles = state.available_profiles || ["core-lean", "core"];
  select.innerHTML = "";
  for (const p of profiles) {
    const opt = document.createElement("option");
    opt.value = p;
    opt.textContent = p;
    if (p === (isAuto ? state.baseline_profile : state.manual_profile)) {
      opt.selected = true;
    }
    select.appendChild(opt);
  }

  const ap = state.active_profile_state || {
    active_profile: "core-lean",
    active_skills_count: 0,
    catalog_skills_count: 360,
  };
  el<HTMLSpanElement>("badge-mode").textContent = isAuto ? "AUTO-JIT" : "MANUAL";
  el<HTMLSpanElement>("badge-count").textContent =
    `${ap.active_skills_count} / ${ap.catalog_skills_count} skills`;

  const hotWrap = el<HTMLDivElement>("active-skills");
  hotWrap.innerHTML = "";
  for (const sk of state.active_skills || []) {
    const chip = document.createElement("span");
    chip.className = "chip";
    chip.textContent = sk;
    hotWrap.appendChild(chip);
  }

  const pinWrap = el<HTMLDivElement>("pinned-skills");
  pinWrap.innerHTML = "";
  if (!state.pinned_skills || state.pinned_skills.length === 0) {
    const empty = document.createElement("span");
    empty.className = "muted";
    empty.textContent = "None (Auto-JIT detects per turn)";
    pinWrap.appendChild(empty);
  } else {
    for (const sk of state.pinned_skills) {
      const chip = document.createElement("span");
      chip.className = "chip pin";
      chip.textContent = `${sk} ×`;
      chip.title = "Click to unpin";
      chip.onclick = async () => {
        setStatus(`Unpinning ${sk}...`);
        const res = await app.callServerTool({
          name: "app_unpin_skill",
          arguments: { skill: sk },
        });
        render((res.structuredContent as RoutingState) || null);
        setStatus(`Unpinned ${sk}`);
      };
      pinWrap.appendChild(chip);
    }
  }
}

app.ontoolresult = (result) => {
  if (result?.structuredContent) {
    render(result.structuredContent as RoutingState);
    setStatus("Ready");
  }
};

app.onhostcontextchanged = (ctx) => {
  if (ctx.theme) applyDocumentTheme(ctx.theme);
  if (ctx.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
};

async function init() {
  await app.connect();
  const ctx = app.getHostContext();
  if (ctx?.theme) applyDocumentTheme(ctx.theme);
  if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);

  el<HTMLButtonElement>("btn-auto").onclick = async () => {
    setStatus("Switching to Auto-JIT (core-lean baseline)...");
    const res = await app.callServerTool({
      name: "app_set_mode",
      arguments: { mode: "auto", profile: "core-lean" },
    });
    render((res.structuredContent as RoutingState) || null);
    setStatus("Mode set to Auto-JIT");
  };

  el<HTMLButtonElement>("btn-manual").onclick = async () => {
    const prof = el<HTMLSelectElement>("profile-select").value || "core-lean";
    setStatus(`Switching to manual profile: ${prof}...`);
    const res = await app.callServerTool({
      name: "app_set_mode",
      arguments: { mode: "manual", profile: prof },
    });
    render((res.structuredContent as RoutingState) || null);
    setStatus(`Manual profile active: ${prof}`);
  };

  el<HTMLButtonElement>("btn-apply-profile").onclick = async () => {
    const prof = el<HTMLSelectElement>("profile-select").value || "core-lean";
    const mode = currentState?.mode === "auto" ? "auto" : "manual";
    setStatus(`Applying ${prof} (${mode})...`);
    const res = await app.callServerTool({
      name: "app_set_mode",
      arguments: { mode, profile: prof },
    });
    render((res.structuredContent as RoutingState) || null);
    setStatus(`Applied ${prof}`);
  };

  el<HTMLButtonElement>("btn-pin").onclick = async () => {
    const inp = el<HTMLInputElement>("pin-input");
    const sk = inp.value.trim();
    if (!sk) return;
    setStatus(`Pinning ${sk}...`);
    const res = await app.callServerTool({
      name: "app_pin_skill",
      arguments: { skill: sk },
    });
    inp.value = "";
    render((res.structuredContent as RoutingState) || null);
    setStatus(`Pinned ${sk}`);
  };

  el<HTMLButtonElement>("btn-test").onclick = async () => {
    const task = el<HTMLInputElement>("test-input").value.trim();
    if (!task) return;
    setStatus("Testing Auto-JIT router...");
    const res = await app.callServerTool({
      name: "app_test_route",
      arguments: { task },
    });
    const out = el<HTMLPreElement>("test-output");
    out.textContent = JSON.stringify(res.structuredContent, null, 2);
    setStatus("Route test completed");
  };

  // Load initial state in case opened fresh
  const stateRes = await app.callServerTool({
    name: "app_get_state",
    arguments: {},
  });
  render((stateRes.structuredContent as RoutingState) || null);
  setStatus("Connected");
}

init().catch((err) => setStatus(`Init error: ${err}`, true));
