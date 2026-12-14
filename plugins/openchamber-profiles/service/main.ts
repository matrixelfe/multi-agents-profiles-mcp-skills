import { execFile } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { promisify } from 'node:util';
import type { GuestStatusRow, GuestStatusView } from '@openchamber/sdk';

const execFileAsync = promisify(execFile);

type ProfileInfo = {
  name: string;
  description: string;
  skills: string[];
  mcpServers: string[];
};

type RoutingSnapshot = {
  mode: 'auto' | 'manual';
  baseline_profile: string;
  manual_profile: string;
  active_profile: string;
  active_skills: string[];
  active_skills_count: number;
  catalog_skills_count: number;
  pinned_skills: string[];
  profiles: ProfileInfo[];
  available_profiles: string[];
  updated_at: string | null;
};

const HOME = os.homedir();
const AGENTS_DIR = path.join(HOME, '.agents');
const TOOLING_DIR = path.join(AGENTS_DIR, 'tooling');
const PROFILES_DIR = path.join(TOOLING_DIR, 'profiles');
const ROUTING_MODE_FILE = path.join(TOOLING_DIR, 'state', 'routing-mode.json');
const ACTIVE_PROFILE_FILE = path.join(TOOLING_DIR, 'state', 'active-profile.json');
const ACTIVE_SKILLS_DIR = path.join(AGENTS_DIR, 'skills');
const CATALOG_SKILLS_DIR = path.join(AGENTS_DIR, 'catalog', 'skills');

const FALLBACK_DESCRIPTIONS: Record<string, string> = {
  'core-lean': 'Base ultraligera (8 skills esenciales) con carga progresiva Auto-JIT desde la bóveda en frío.',
  core: 'Perfil general equilibrado con herramientas clave de desarrollo, documentación y revisión.',
  web: 'Desarrollo web, frontend, full-stack, APIs y depuración con DevTools.',
  android: 'Desarrollo Android, Kotlin, Gradle, emulador y herramientas ADB.',
  gamedev: 'Desarrollo de videojuegos, motores, shaders y rendimiento gráfico.',
  research: 'Investigación técnica, síntesis de fuentes y análisis estructurado.',
  reverse: 'Ingeniería inversa, análisis binario y desensamblado.',
  'windows-native': 'Desarrollo nativo en Windows, Win32, PowerShell y automatización del sistema.',
  'browser-automation': 'Automatización web con agent-browser, DevTools y pruebas E2E.',
  experimental: 'Skills experimentales y flujos en evaluación.',
};

function safeReadJson(filePath: string): Record<string, unknown> | null {
  try {
    const raw = fs.readFileSync(filePath, 'utf8').replace(/^\uFEFF/, '');
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === 'object' ? (parsed as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

function listDirNames(dirPath: string): string[] {
  try {
    return fs
      .readdirSync(dirPath, { withFileTypes: true })
      .filter((entry) => entry.isDirectory() || entry.isSymbolicLink())
      .map((entry) => entry.name)
      .sort((a, b) => a.localeCompare(b));
  } catch {
    return [];
  }
}

function parseProfileYaml(filePath: string): ProfileInfo {
  const name = path.basename(filePath, '.yaml');
  let description = FALLBACK_DESCRIPTIONS[name] ?? `Perfil ${name}`;
  const skills: string[] = [];
  const mcpServers: string[] = [];

  try {
    const raw = fs.readFileSync(filePath, 'utf8').replace(/^\uFEFF/, '');
    let section: 'none' | 'skills' | 'mcp' = 'none';
    for (const line of raw.split(/\r?\n/)) {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith('#')) continue;

      const descMatch = /^description:\s*(.+)$/.exec(trimmed);
      if (descMatch) {
        const cleaned = descMatch[1].trim().replace(/^["']|["']$/g, '');
        if (cleaned) description = cleaned;
        section = 'none';
        continue;
      }

      if (/^skills:\s*\[.*\]$/.test(trimmed)) {
        section = 'none';
        continue;
      }
      if (/^skills:\s*$/.test(trimmed)) {
        section = 'skills';
        continue;
      }
      if (/^mcp_servers:\s*\[.*\]$/.test(trimmed)) {
        section = 'none';
        continue;
      }
      if (/^mcp_servers:\s*$/.test(trimmed)) {
        section = 'mcp';
        continue;
      }
      if (/^[a-zA-Z0-9_-]+:/.test(trimmed)) {
        section = 'none';
        continue;
      }

      if (trimmed.startsWith('- ')) {
        const item = trimmed.slice(2).trim().replace(/^["']|["']$/g, '');
        if (!item) continue;
        if (section === 'skills') skills.push(item);
        else if (section === 'mcp') mcpServers.push(item);
      }
    }
  } catch {
    // Keep fallback metadata
  }

  return { name, description, skills, mcpServers };
}

function listProfiles(): ProfileInfo[] {
  try {
    const files = fs
      .readdirSync(PROFILES_DIR)
      .filter((f) => f.endsWith('.yaml'))
      .sort((a, b) => a.localeCompare(b));
    if (files.length === 0) {
      return [
        { name: 'core-lean', description: FALLBACK_DESCRIPTIONS['core-lean'], skills: [], mcpServers: [] },
        { name: 'core', description: FALLBACK_DESCRIPTIONS['core'], skills: [], mcpServers: [] },
      ];
    }
    return files.map((f) => parseProfileYaml(path.join(PROFILES_DIR, f)));
  } catch {
    return [
      { name: 'core-lean', description: FALLBACK_DESCRIPTIONS['core-lean'], skills: [], mcpServers: [] },
      { name: 'core', description: FALLBACK_DESCRIPTIONS['core'], skills: [], mcpServers: [] },
    ];
  }
}

function readSnapshot(): RoutingSnapshot {
  const modeDoc = safeReadJson(ROUTING_MODE_FILE) ?? {};
  const activeDoc = safeReadJson(ACTIVE_PROFILE_FILE) ?? {};
  const activeSkills = listDirNames(ACTIVE_SKILLS_DIR);
  const catalogSkills = listDirNames(CATALOG_SKILLS_DIR);
  const profiles = listProfiles();

  const rawMode = String(modeDoc.mode ?? 'auto').toLowerCase();
  const mode: 'auto' | 'manual' = rawMode === 'manual' ? 'manual' : 'auto';
  const baselineProfile = String(modeDoc.baseline_profile ?? 'core-lean');
  const activeProfile = String(activeDoc.active_profile ?? activeDoc.profile ?? baselineProfile);
  const manualProfile = String(modeDoc.manual_profile ?? activeProfile);
  const pinnedSkills = Array.isArray(modeDoc.pinned_skills)
    ? modeDoc.pinned_skills.map((s) => String(s).trim()).filter(Boolean)
    : [];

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
    updated_at: typeof modeDoc.updated_at === 'string' ? modeDoc.updated_at : null,
  };
}

function resolveAgentToolingBin(): string {
  const winVenv = path.join(HOME, '.python', 'Scripts', 'agent-tooling.exe');
  if (process.platform === 'win32' && fs.existsSync(winVenv)) {
    return winVenv;
  }
  return 'agent-tooling';
}

async function runAgentTooling(args: string[]): Promise<unknown> {
  const bin = resolveAgentToolingBin();
  try {
    const { stdout } = await execFileAsync(bin, args, {
      timeout: 20000,
      windowsHide: true,
      maxBuffer: 2 * 1024 * 1024,
    });
    const text = stdout.trim();
    if (!text) return {};
    try {
      return JSON.parse(text);
    } catch {
      return { raw: text };
    }
  } catch (err: unknown) {
    const e = err as { code?: string; stderr?: string; message?: string };
    if (e.code === 'ENOENT' && bin !== 'agent-tooling') {
      const { stdout } = await execFileAsync('agent-tooling', args, {
        timeout: 20000,
        windowsHide: true,
        maxBuffer: 2 * 1024 * 1024,
      });
      const text = stdout.trim();
      return text ? JSON.parse(text) : {};
    }
    throw new Error(e.stderr?.trim() || e.message || 'Error al ejecutar agent-tooling');
  }
}

function truncate(text: string, max: number): string {
  const clean = text.trim();
  if (clean.length <= max) return clean;
  return `${clean.slice(0, max - 1)}…`;
}

function buildStatusView(snapshot: RoutingSnapshot): GuestStatusView {
  const isAuto = snapshot.mode === 'auto';
  const selectedProfile = isAuto ? snapshot.baseline_profile : snapshot.manual_profile;
  const profileMeta = snapshot.profiles.find((p) => p.name === selectedProfile);
  const profileDesc =
    profileMeta?.description ??
    FALLBACK_DESCRIPTIONS[selectedProfile] ??
    `Perfil ${selectedProfile}`;

  const profileOptions = snapshot.profiles.slice(0, 16).map((p) => ({
    value: p.name,
    label: p.name,
  }));
  if (!profileOptions.some((o) => o.value === selectedProfile)) {
    profileOptions.unshift({ value: selectedProfile, label: selectedProfile });
  }

  const rows: GuestStatusRow[] = [
    {
      kind: 'line',
      id: 'mode-row',
      label: 'Modo',
      dot: isAuto ? 'success' : 'accent',
      content: {
        kind: 'segmented',
        id: 'routing-mode',
        label: 'Modo de enrutamiento',
        value: snapshot.mode,
        options: [
          { value: 'auto', label: 'Auto-JIT' },
          { value: 'manual', label: 'Manual' },
        ],
      },
    },
    {
      kind: 'line',
      id: 'profile-row',
      label: isAuto ? 'Perfil base' : 'Perfil activo',
      icon: 'layers',
      actions: [
        {
          kind: 'select',
          id: 'profile-select',
          label: 'Seleccionar perfil',
          value: selectedProfile,
          options: profileOptions.slice(0, 16),
        },
      ],
    },
    {
      kind: 'line',
      id: 'skills-row',
      label: 'Skills activas',
      dot: 'info',
      value: `${snapshot.active_skills_count} / ${snapshot.catalog_skills_count}`,
      badge: {
        label: isAuto ? 'Bóveda fría' : 'Fijo',
        tone: isAuto ? 'success' : 'info',
      },
      tooltip: `Perfil activo en disco: ${snapshot.active_profile}`,
    },
  ];

  if (snapshot.pinned_skills.length > 0) {
    rows.push({
      kind: 'line',
      id: 'pinned-row',
      label: 'Fijadas',
      content: {
        kind: 'chips',
        chips: snapshot.pinned_skills.slice(0, 6).map((sk, idx) => ({
          id: `pin-${idx}`,
          label: truncate(sk, 28),
          tone: 'accent',
        })),
      },
    });
  } else {
    rows.push({
      kind: 'line',
      id: 'pinned-row',
      label: 'Fijadas',
      value: isAuto ? 'Ninguna (Auto-JIT)' : 'Ninguna',
      valueTone: 'muted',
    });
  }

  rows.push({
    kind: 'note',
    id: 'profile-desc',
    text: truncate(profileDesc, 280),
    tone: 'muted',
  });

  const summary = truncate(
    `${isAuto ? 'Auto-JIT' : 'Manual'} · ${selectedProfile} (${snapshot.active_skills_count}/${snapshot.catalog_skills_count})`,
    60,
  );

  return { rows, summary };
}

function readBody(req: http.IncomingMessage): Promise<string> {
  return new Promise((resolve, reject) => {
    let data = '';
    req.on('data', (chunk) => {
      data += chunk;
      if (data.length > 1024 * 1024) {
        reject(new Error('Body too large'));
      }
    });
    req.on('end', () => resolve(data));
    req.on('error', reject);
  });
}

function sendJson(res: http.ServerResponse, status: number, payload: unknown): void {
  res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' });
  res.end(JSON.stringify(payload));
}

const token = process.env.OPENCHAMBER_SERVICE_TOKEN ?? '';
const port = Number(process.env.OPENCHAMBER_SERVICE_PORT ?? '0');

const server = http.createServer(async (req, res) => {
  if (!token || req.headers.authorization !== `Bearer ${token}`) {
    res.writeHead(401).end();
    return;
  }

  const url = new URL(req.url ?? '/', 'http://127.0.0.1');
  const pathname = url.pathname;
  const method = (req.method ?? 'GET').toUpperCase();

  try {
    if (pathname === '/health' && method === 'GET') {
      sendJson(res, 200, { ok: true });
      return;
    }

    if (pathname === '/status' && method === 'GET') {
      const snapshot = readSnapshot();
      sendJson(res, 200, buildStatusView(snapshot));
      return;
    }

    if (pathname === '/status' && method === 'POST') {
      const raw = await readBody(req);
      const event = raw ? (JSON.parse(raw) as { id?: string; value?: string }) : {};
      const current = readSnapshot();

      if (event.id === 'routing-mode' && (event.value === 'auto' || event.value === 'manual')) {
        const targetProfile =
          event.value === 'auto' ? current.baseline_profile : current.manual_profile;
        await runAgentTooling(['mode', 'set', event.value, '--profile', targetProfile]);
        sendJson(res, 200, { ok: true });
        return;
      }

      if (event.id === 'profile-select' && typeof event.value === 'string' && event.value.trim()) {
        const nextProfile = event.value.trim();
        await runAgentTooling(['mode', 'set', current.mode, '--profile', nextProfile]);
        sendJson(res, 200, { ok: true });
        return;
      }

      sendJson(res, 400, { message: `Acción desconocida: ${event.id ?? '(vacío)'}` });
      return;
    }

    if (pathname === '/api/state' && method === 'GET') {
      sendJson(res, 200, readSnapshot());
      return;
    }

    if (pathname === '/api/mode' && method === 'POST') {
      const raw = await readBody(req);
      const body = raw ? (JSON.parse(raw) as { mode?: string; profile?: string }) : {};
      const mode = body.mode === 'manual' ? 'manual' : 'auto';
      const args = ['mode', 'set', mode];
      if (typeof body.profile === 'string' && body.profile.trim()) {
        args.push('--profile', body.profile.trim());
      }
      await runAgentTooling(args);
      sendJson(res, 200, readSnapshot());
      return;
    }

    if (pathname === '/api/pin' && method === 'POST') {
      const raw = await readBody(req);
      const body = raw ? (JSON.parse(raw) as { skill?: string }) : {};
      const skill = typeof body.skill === 'string' ? body.skill.trim() : '';
      if (!skill) {
        sendJson(res, 400, { message: 'Debes indicar el nombre de la skill.' });
        return;
      }
      await runAgentTooling(['mode', 'pin', skill]);
      sendJson(res, 200, readSnapshot());
      return;
    }

    if (pathname === '/api/unpin' && method === 'POST') {
      const raw = await readBody(req);
      const body = raw ? (JSON.parse(raw) as { skill?: string }) : {};
      const skill = typeof body.skill === 'string' ? body.skill.trim() : '';
      if (!skill) {
        sendJson(res, 400, { message: 'Debes indicar la skill a desfijar.' });
        return;
      }
      await runAgentTooling(['mode', 'unpin', skill]);
      sendJson(res, 200, readSnapshot());
      return;
    }

    if (pathname === '/api/test-route' && method === 'POST') {
      const raw = await readBody(req);
      const body = raw ? (JSON.parse(raw) as { task?: string; workspace?: string }) : {};
      const task = typeof body.task === 'string' ? body.task.trim() : '';
      if (!task) {
        sendJson(res, 400, { message: 'Escribe una tarea de prueba.' });
        return;
      }
      const args = ['auto-route', '--task', task];
      if (typeof body.workspace === 'string' && body.workspace.trim()) {
        args.push('--workspace', body.workspace.trim());
      }
      const result = await runAgentTooling(args);
      sendJson(res, 200, result);
      return;
    }

    sendJson(res, 404, { message: 'Not found' });
  } catch (err: unknown) {
    const msg = err instanceof Error ? err.message : String(err);
    sendJson(res, 500, { message: msg });
  }
});

server.listen(port, '127.0.0.1');
