// service/main.ts
import { execFile } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { promisify } from "node:util";
var execFileAsync = promisify(execFile);
var HOME = os.homedir();
var AGENTS_DIR = path.join(HOME, ".agents");
var TOOLING_DIR = path.join(AGENTS_DIR, "tooling");
var PROFILES_DIR = path.join(TOOLING_DIR, "profiles");
var ROUTING_MODE_FILE = path.join(TOOLING_DIR, "state", "routing-mode.json");
var ACTIVE_PROFILE_FILE = path.join(TOOLING_DIR, "state", "active-profile.json");
var ACTIVE_SKILLS_DIR = path.join(AGENTS_DIR, "skills");
var CATALOG_SKILLS_DIR = path.join(AGENTS_DIR, "catalog", "skills");
var FALLBACK_DESCRIPTIONS = {
  "core-lean": "Base ultraligera (8 skills esenciales) con carga progresiva Auto-JIT desde la b\xF3veda en fr\xEDo.",
  core: "Perfil general equilibrado con herramientas clave de desarrollo, documentaci\xF3n y revisi\xF3n.",
  web: "Desarrollo web, frontend, full-stack, APIs y depuraci\xF3n con DevTools.",
  android: "Desarrollo Android, Kotlin, Gradle, emulador y herramientas ADB.",
  gamedev: "Desarrollo de videojuegos, motores, shaders y rendimiento gr\xE1fico.",
  research: "Investigaci\xF3n t\xE9cnica, s\xEDntesis de fuentes y an\xE1lisis estructurado.",
  reverse: "Ingenier\xEDa inversa, an\xE1lisis binario y desensamblado.",
  "windows-native": "Desarrollo nativo en Windows, Win32, PowerShell y automatizaci\xF3n del sistema.",
  "browser-automation": "Automatizaci\xF3n web con agent-browser, DevTools y pruebas E2E.",
  experimental: "Skills experimentales y flujos en evaluaci\xF3n."
};
function safeReadJson(filePath) {
  try {
    const raw = fs.readFileSync(filePath, "utf8").replace(/^\uFEFF/, "");
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" ? parsed : null;
  } catch {
    return null;
  }
}
function listDirNames(dirPath) {
  try {
    return fs.readdirSync(dirPath, { withFileTypes: true }).filter((entry) => entry.isDirectory() || entry.isSymbolicLink()).map((entry) => entry.name).sort((a, b) => a.localeCompare(b));
  } catch {
    return [];
  }
}
function parseProfileYaml(filePath) {
  const name = path.basename(filePath, ".yaml");
  let description = FALLBACK_DESCRIPTIONS[name] ?? `Perfil ${name}`;
  const skills = [];
  const mcpServers = [];
  try {
    const raw = fs.readFileSync(filePath, "utf8").replace(/^\uFEFF/, "");
    let section = "none";
    for (const line of raw.split(/\r?\n/)) {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith("#")) continue;
      const descMatch = /^description:\s*(.+)$/.exec(trimmed);
      if (descMatch) {
        const cleaned = descMatch[1].trim().replace(/^["']|["']$/g, "");
        if (cleaned) description = cleaned;
        section = "none";
        continue;
      }
      if (/^skills:\s*\[.*\]$/.test(trimmed)) {
        section = "none";
        continue;
      }
      if (/^skills:\s*$/.test(trimmed)) {
        section = "skills";
        continue;
      }
      if (/^mcp_servers:\s*\[.*\]$/.test(trimmed)) {
        section = "none";
        continue;
      }
      if (/^mcp_servers:\s*$/.test(trimmed)) {
        section = "mcp";
        continue;
      }
      if (/^[a-zA-Z0-9_-]+:/.test(trimmed)) {
        section = "none";
        continue;
      }
      if (trimmed.startsWith("- ")) {
        const item = trimmed.slice(2).trim().replace(/^["']|["']$/g, "");
        if (!item) continue;
        if (section === "skills") skills.push(item);
        else if (section === "mcp") mcpServers.push(item);
      }
    }
  } catch {
  }
  return { name, description, skills, mcpServers };
}
function listProfiles() {
  try {
    const files = fs.readdirSync(PROFILES_DIR).filter((f) => f.endsWith(".yaml")).sort((a, b) => a.localeCompare(b));
    if (files.length === 0) {
      return [
        { name: "core-lean", description: FALLBACK_DESCRIPTIONS["core-lean"], skills: [], mcpServers: [] },
        { name: "core", description: FALLBACK_DESCRIPTIONS["core"], skills: [], mcpServers: [] }
      ];
    }
    return files.map((f) => parseProfileYaml(path.join(PROFILES_DIR, f)));
  } catch {
    return [
      { name: "core-lean", description: FALLBACK_DESCRIPTIONS["core-lean"], skills: [], mcpServers: [] },
      { name: "core", description: FALLBACK_DESCRIPTIONS["core"], skills: [], mcpServers: [] }
    ];
  }
}
function readSnapshot() {
  const modeDoc = safeReadJson(ROUTING_MODE_FILE) ?? {};
  const activeDoc = safeReadJson(ACTIVE_PROFILE_FILE) ?? {};
  const activeSkills = listDirNames(ACTIVE_SKILLS_DIR);
  const catalogSkills = listDirNames(CATALOG_SKILLS_DIR);
  const profiles = listProfiles();
  const rawMode = String(modeDoc.mode ?? "auto").toLowerCase();
  const mode = rawMode === "manual" ? "manual" : "auto";
  const baselineProfile = String(modeDoc.baseline_profile ?? "core-lean");
  const activeProfile = String(activeDoc.active_profile ?? activeDoc.profile ?? baselineProfile);
  const manualProfile = String(modeDoc.manual_profile ?? activeProfile);
  const pinnedSkills = Array.isArray(modeDoc.pinned_skills) ? modeDoc.pinned_skills.map((s) => String(s).trim()).filter(Boolean) : [];
  return {
    mode,
    baseline_profile: baselineProfile,
    manual_profile: manualProfile,
    active_profile: activeProfile,
    active_skills: activeSkills,
    active_skills_count: activeSkills.length,
    catalog_skills_count: catalogSkills.length,
    pinned_skills: pinnedSkills,
    profiles,
    available_profiles: profiles.map((p) => p.name),
    updated_at: typeof modeDoc.updated_at === "string" ? modeDoc.updated_at : null
  };
}
function resolveAgentToolingBin() {
  const winVenv = path.join(HOME, ".python", "Scripts", "agent-tooling.exe");
  if (process.platform === "win32" && fs.existsSync(winVenv)) {
    return winVenv;
  }
  return "agent-tooling";
}
async function runAgentTooling(args) {
  const bin = resolveAgentToolingBin();
  try {
    const { stdout } = await execFileAsync(bin, args, {
      timeout: 2e4,
      windowsHide: true,
      maxBuffer: 2 * 1024 * 1024
    });
    const text = stdout.trim();
    if (!text) return {};
    try {
      return JSON.parse(text);
    } catch {
      return { raw: text };
    }
  } catch (err) {
    const e = err;
    if (e.code === "ENOENT" && bin !== "agent-tooling") {
      const { stdout } = await execFileAsync("agent-tooling", args, {
        timeout: 2e4,
        windowsHide: true,
        maxBuffer: 2 * 1024 * 1024
      });
      const text = stdout.trim();
      return text ? JSON.parse(text) : {};
    }
    throw new Error(e.stderr?.trim() || e.message || "Error al ejecutar agent-tooling");
  }
}
function truncate(text, max) {
  const clean = text.trim();
  if (clean.length <= max) return clean;
  return `${clean.slice(0, max - 1)}\u2026`;
}
function buildStatusView(snapshot) {
  const isAuto = snapshot.mode === "auto";
  const selectedProfile = isAuto ? snapshot.baseline_profile : snapshot.manual_profile;
  const profileMeta = snapshot.profiles.find((p) => p.name === selectedProfile);
  const profileDesc = profileMeta?.description ?? FALLBACK_DESCRIPTIONS[selectedProfile] ?? `Perfil ${selectedProfile}`;
  const profileOptions = snapshot.profiles.slice(0, 16).map((p) => ({
    value: p.name,
    label: p.name
  }));
  if (!profileOptions.some((o) => o.value === selectedProfile)) {
    profileOptions.unshift({ value: selectedProfile, label: selectedProfile });
  }
  const rows = [
    {
      kind: "line",
      id: "mode-row",
      label: "Modo",
      dot: isAuto ? "success" : "accent",
      content: {
        kind: "segmented",
        id: "routing-mode",
        label: "Modo de enrutamiento",
        value: snapshot.mode,
        options: [
          { value: "auto", label: "Auto-JIT" },
          { value: "manual", label: "Manual" }
        ]
      }
    },
    {
      kind: "line",
      id: "profile-row",
      label: isAuto ? "Perfil base" : "Perfil activo",
      icon: "layers",
      actions: [
        {
          kind: "select",
          id: "profile-select",
          label: "Seleccionar perfil",
          value: selectedProfile,
          options: profileOptions.slice(0, 16)
        }
      ]
    },
    {
      kind: "line",
      id: "skills-row",
      label: "Skills activas",
      dot: "info",
      value: `${snapshot.active_skills_count} / ${snapshot.catalog_skills_count}`,
      badge: {
        label: isAuto ? "B\xF3veda fr\xEDa" : "Fijo",
        tone: isAuto ? "success" : "info"
      },
      tooltip: `Perfil activo en disco: ${snapshot.active_profile}`
    }
  ];
  if (snapshot.pinned_skills.length > 0) {
    rows.push({
      kind: "line",
      id: "pinned-row",
      label: "Fijadas",
      content: {
        kind: "chips",
        chips: snapshot.pinned_skills.slice(0, 6).map((sk, idx) => ({
          id: `pin-${idx}`,
          label: truncate(sk, 28),
          tone: "accent"
        }))
      }
    });
  } else {
    rows.push({
      kind: "line",
      id: "pinned-row",
      label: "Fijadas",
      value: isAuto ? "Ninguna (Auto-JIT)" : "Ninguna",
      valueTone: "muted"
    });
  }
  rows.push({
    kind: "note",
    id: "profile-desc",
    text: truncate(profileDesc, 280),
    tone: "muted"
  });
  const summary = truncate(
    `${isAuto ? "Auto-JIT" : "Manual"} \xB7 ${selectedProfile} (${snapshot.active_skills_count}/${snapshot.catalog_skills_count})`,
    60
  );
  return { rows, summary };
}
function readBody(req) {
  return new Promise((resolve, reject) => {
    let data = "";
    req.on("data", (chunk) => {
      data += chunk;
      if (data.length > 1024 * 1024) {
        reject(new Error("Body too large"));
      }
    });
    req.on("end", () => resolve(data));
    req.on("error", reject);
  });
}
function sendJson(res, status, payload) {
  res.writeHead(status, { "Content-Type": "application/json; charset=utf-8" });
  res.end(JSON.stringify(payload));
}
var token = process.env.OPENCHAMBER_SERVICE_TOKEN ?? "";
var port = Number(process.env.OPENCHAMBER_SERVICE_PORT ?? "0");
var server = http.createServer(async (req, res) => {
  if (!token || req.headers.authorization !== `Bearer ${token}`) {
    res.writeHead(401).end();
    return;
  }
  const url = new URL(req.url ?? "/", "http://127.0.0.1");
  const pathname = url.pathname;
  const method = (req.method ?? "GET").toUpperCase();
  try {
    if (pathname === "/health" && method === "GET") {
      sendJson(res, 200, { ok: true });
      return;
    }
    if (pathname === "/status" && method === "GET") {
      const snapshot = readSnapshot();
      sendJson(res, 200, buildStatusView(snapshot));
      return;
    }
    if (pathname === "/status" && method === "POST") {
      const raw = await readBody(req);
      const event = raw ? JSON.parse(raw) : {};
      const current = readSnapshot();
      if (event.id === "routing-mode" && (event.value === "auto" || event.value === "manual")) {
        const targetProfile = event.value === "auto" ? current.baseline_profile : current.manual_profile;
        await runAgentTooling(["mode", "set", event.value, "--profile", targetProfile]);
        sendJson(res, 200, { ok: true });
        return;
      }
      if (event.id === "profile-select" && typeof event.value === "string" && event.value.trim()) {
        const nextProfile = event.value.trim();
        await runAgentTooling(["mode", "set", current.mode, "--profile", nextProfile]);
        sendJson(res, 200, { ok: true });
        return;
      }
      sendJson(res, 400, { message: `Acci\xF3n desconocida: ${event.id ?? "(vac\xEDo)"}` });
      return;
    }
    if (pathname === "/api/state" && method === "GET") {
      sendJson(res, 200, readSnapshot());
      return;
    }
    if (pathname === "/api/mode" && method === "POST") {
      const raw = await readBody(req);
      const body = raw ? JSON.parse(raw) : {};
      const mode = body.mode === "manual" ? "manual" : "auto";
      const args = ["mode", "set", mode];
      if (typeof body.profile === "string" && body.profile.trim()) {
        args.push("--profile", body.profile.trim());
      }
      await runAgentTooling(args);
      sendJson(res, 200, readSnapshot());
      return;
    }
    if (pathname === "/api/pin" && method === "POST") {
      const raw = await readBody(req);
      const body = raw ? JSON.parse(raw) : {};
      const skill = typeof body.skill === "string" ? body.skill.trim() : "";
      if (!skill) {
        sendJson(res, 400, { message: "Debes indicar el nombre de la skill." });
        return;
      }
      await runAgentTooling(["mode", "pin", skill]);
      sendJson(res, 200, readSnapshot());
      return;
    }
    if (pathname === "/api/unpin" && method === "POST") {
      const raw = await readBody(req);
      const body = raw ? JSON.parse(raw) : {};
      const skill = typeof body.skill === "string" ? body.skill.trim() : "";
      if (!skill) {
        sendJson(res, 400, { message: "Debes indicar la skill a desfijar." });
        return;
      }
      await runAgentTooling(["mode", "unpin", skill]);
      sendJson(res, 200, readSnapshot());
      return;
    }
    if (pathname === "/api/test-route" && method === "POST") {
      const raw = await readBody(req);
      const body = raw ? JSON.parse(raw) : {};
      const task = typeof body.task === "string" ? body.task.trim() : "";
      if (!task) {
        sendJson(res, 400, { message: "Escribe una tarea de prueba." });
        return;
      }
      const args = ["auto-route", "--task", task];
      if (typeof body.workspace === "string" && body.workspace.trim()) {
        args.push("--workspace", body.workspace.trim());
      }
      const result = await runAgentTooling(args);
      sendJson(res, 200, result);
      return;
    }
    sendJson(res, 404, { message: "Not found" });
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    sendJson(res, 500, { message: msg });
  }
});
server.listen(port, "127.0.0.1");
