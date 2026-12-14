import { connectHost } from '@openchamber/sdk';
import {
  applyHostReady,
  mountBadge,
  mountBanner,
  mountButton,
  mountSelect,
  mountSeparator,
  mountSpinner,
  mountTabs,
  mountTextField,
} from '@openchamber/sdk/ui';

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

const host = connectHost();
const root = document.querySelector<HTMLElement>('#root')!;

let mounted = false;
let busy = false;
let currentDirectory: string | null = null;
let state: RoutingSnapshot | null = null;
let pinDraft = '';
let testDraft = '';

let headerBadgesEl: HTMLElement;
let modeMount: ReturnType<typeof mountTabs>;
let profileSelectMount: ReturnType<typeof mountSelect>;
let profileDescEl: HTMLElement;
let activeSkillsEl: HTMLElement;
let pinnedSkillsEl: HTMLElement;
let pinFieldMount: ReturnType<typeof mountTextField>;
let pinBtnMount: ReturnType<typeof mountButton>;
let testFieldMount: ReturnType<typeof mountTextField>;
let testBtnMount: ReturnType<typeof mountButton>;
let testResultEl: HTMLPreElement;
let bannerHostEl: HTMLElement;
let bannerHandle: ReturnType<typeof mountBanner> | null = null;

function showError(message: string) {
  bannerHandle?.dispose();
  bannerHandle = mountBanner(bannerHostEl, {
    tone: 'error',
    title: 'Error de perfiles',
    body: message,
  });
}

function clearError() {
  bannerHandle?.dispose();
  bannerHandle = null;
}

async function serviceJson<T>(method: 'GET' | 'POST', path: string, payload?: unknown): Promise<T> {
  const res = await host.serviceRequest({
    method,
    path,
    body: payload !== undefined ? JSON.stringify(payload) : undefined,
  });
  const parsed = res.body ? JSON.parse(res.body) : {};
  if (res.status < 200 || res.status >= 300) {
    throw new Error(parsed.message || `Error HTTP ${res.status}`);
  }
  return parsed as T;
}

function renderState(next: RoutingSnapshot) {
  state = next;
  const isAuto = next.mode === 'auto';
  const selectedProfile = isAuto ? next.baseline_profile : next.manual_profile;
  const profileMeta = next.profiles.find((p) => p.name === selectedProfile);

  headerBadgesEl.innerHTML = '';
  mountBadge(headerBadgesEl, {
    label: isAuto ? 'AUTO-JIT' : 'MANUAL',
    tone: isAuto ? 'success' : 'primary',
  });
  mountBadge(headerBadgesEl, {
    label: `${next.active_skills_count} / ${next.catalog_skills_count} skills`,
    tone: 'neutral',
  });
  mountBadge(headerBadgesEl, {
    label: isAuto ? 'Bóveda fría' : `Fijo: ${next.active_profile}`,
    tone: 'info',
  });

  modeMount.update({ activeId: next.mode });

  const options = next.profiles.map((p) => ({
    id: p.name,
    label: p.name,
    hint: p.skills.length > 0 ? `${p.skills.length} skills` : undefined,
  }));
  profileSelectMount.update({
    label: isAuto ? 'Perfil base (Auto-JIT)' : 'Perfil activo (Manual)',
    value: selectedProfile,
    options,
    disabled: busy,
  });

  profileDescEl.textContent =
    profileMeta?.description || `Perfil ${selectedProfile}`;

  activeSkillsEl.innerHTML = '';
  if (next.active_skills.length === 0) {
    const empty = document.createElement('span');
    empty.className = 'oc-muted';
    empty.textContent = 'Sin skills activas en ~/.agents/skills';
    activeSkillsEl.appendChild(empty);
  } else {
    for (const sk of next.active_skills) {
      const chip = document.createElement('span');
      chip.className = 'oc-chip';
      chip.textContent = sk;
      activeSkillsEl.appendChild(chip);
    }
  }

  pinnedSkillsEl.innerHTML = '';
  if (next.pinned_skills.length === 0) {
    const empty = document.createElement('span');
    empty.className = 'oc-muted';
    empty.textContent = isAuto
      ? 'Ninguna (Auto-JIT detecta habilidades por turno)'
      : 'Ninguna skill fijada manualmente';
    pinnedSkillsEl.appendChild(empty);
  } else {
    for (const sk of next.pinned_skills) {
      const chip = document.createElement('button');
      chip.type = 'button';
      chip.className = 'oc-chip pin';
      chip.textContent = `${sk} ×`;
      chip.title = 'Clic para desfijar';
      chip.onclick = () => {
        void handleUnpin(sk);
      };
      pinnedSkillsEl.appendChild(chip);
    }
  }
}

async function refreshState() {
  clearError();
  try {
    const snapshot = await serviceJson<RoutingSnapshot>('GET', '/api/state');
    renderState(snapshot);
  } catch (err) {
    showError(err instanceof Error ? err.message : String(err));
  }
}

async function handleModeChange(nextMode: 'auto' | 'manual') {
  if (!state || busy) return;
  busy = true;
  clearError();
  try {
    const profile = nextMode === 'auto' ? state.baseline_profile : state.manual_profile;
    const updated = await serviceJson<RoutingSnapshot>('POST', '/api/mode', {
      mode: nextMode,
      profile,
    });
    renderState(updated);
    await host.toast({
      kind: 'success',
      message: nextMode === 'auto'
        ? `Auto-JIT activado (base: ${updated.baseline_profile})`
        : `Modo manual: ${updated.manual_profile}`,
    });
  } catch (err) {
    showError(err instanceof Error ? err.message : String(err));
    if (state) renderState(state);
  } finally {
    busy = false;
    if (state) profileSelectMount.update({ disabled: false });
  }
}

async function handleProfileChange(nextProfile: string) {
  if (!state || busy) return;
  busy = true;
  profileSelectMount.update({ disabled: true });
  clearError();
  try {
    const updated = await serviceJson<RoutingSnapshot>('POST', '/api/mode', {
      mode: state.mode,
      profile: nextProfile,
    });
    renderState(updated);
    await host.toast({
      kind: 'success',
      message: `Perfil aplicado: ${nextProfile}`,
    });
  } catch (err) {
    showError(err instanceof Error ? err.message : String(err));
    if (state) renderState(state);
  } finally {
    busy = false;
    profileSelectMount.update({ disabled: false });
  }
}

async function handlePin() {
  const skill = pinDraft.trim();
  if (!skill || busy) return;
  busy = true;
  pinBtnMount.update({ loading: true, disabled: true });
  clearError();
  try {
    const updated = await serviceJson<RoutingSnapshot>('POST', '/api/pin', { skill });
    pinDraft = '';
    pinFieldMount.update({ value: '' });
    renderState(updated);
    await host.toast({ kind: 'success', message: `Skill fijada: ${skill}` });
  } catch (err) {
    showError(err instanceof Error ? err.message : String(err));
  } finally {
    busy = false;
    pinBtnMount.update({ loading: false, disabled: false });
  }
}

async function handleUnpin(skill: string) {
  if (busy) return;
  busy = true;
  clearError();
  try {
    const updated = await serviceJson<RoutingSnapshot>('POST', '/api/unpin', { skill });
    renderState(updated);
    await host.toast({ kind: 'info', message: `Skill desfijada: ${skill}` });
  } catch (err) {
    showError(err instanceof Error ? err.message : String(err));
  } finally {
    busy = false;
  }
}

async function handleTestRoute() {
  const task = testDraft.trim();
  if (!task || busy) return;
  busy = true;
  testBtnMount.update({ loading: true, disabled: true });
  clearError();
  try {
    const result = await serviceJson<unknown>('POST', '/api/test-route', {
      task,
      workspace: currentDirectory ?? undefined,
    });
    testResultEl.hidden = false;
    testResultEl.textContent = JSON.stringify(result, null, 2);
  } catch (err) {
    showError(err instanceof Error ? err.message : String(err));
  } finally {
    busy = false;
    testBtnMount.update({ loading: false, disabled: false });
  }
}

function buildUI() {
  root.innerHTML = '';

  bannerHostEl = document.createElement('div');
  root.appendChild(bannerHostEl);

  // Header row: status badges + refresh
  const headerRow = document.createElement('div');
  headerRow.className = 'oc-row';
  headerBadgesEl = document.createElement('div');
  headerBadgesEl.className = 'oc-chips';
  headerRow.appendChild(headerBadgesEl);

  const refreshWrap = document.createElement('div');
  mountButton(refreshWrap, {
    label: 'Actualizar',
    variant: 'ghost',
    size: 'xs',
    onClick: () => { void refreshState(); },
  });
  headerRow.appendChild(refreshWrap);
  root.appendChild(headerRow);

  // Mode selector
  const modeSection = document.createElement('div');
  modeSection.className = 'oc-section';
  const modeLabel = document.createElement('div');
  modeLabel.className = 'oc-label';
  modeLabel.textContent = 'Modo de enrutamiento';
  modeSection.appendChild(modeLabel);
  modeMount = mountTabs(modeSection, {
    items: [
      { id: 'auto', label: 'Auto-JIT' },
      { id: 'manual', label: 'Manual' },
    ],
    activeId: 'auto',
    onChange: (next) => {
      void handleModeChange(next === 'manual' ? 'manual' : 'auto');
    },
  });
  root.appendChild(modeSection);

  // Profile select + description
  const profileSection = document.createElement('div');
  profileSection.className = 'oc-section';
  profileSelectMount = mountSelect(profileSection, {
    label: 'Perfil base (Auto-JIT)',
    value: 'core-lean',
    options: [{ id: 'core-lean', label: 'core-lean' }],
    searchable: true,
    searchPlaceholder: 'Buscar perfil...',
    onChange: (next) => {
      void handleProfileChange(next);
    },
  });
  profileDescEl = document.createElement('div');
  profileDescEl.className = 'oc-desc';
  profileDescEl.textContent = 'Cargando perfil...';
  profileSection.appendChild(profileDescEl);
  root.appendChild(profileSection);

  mountSeparator(root);

  // Active hot skills
  const activeSection = document.createElement('div');
  activeSection.className = 'oc-section';
  const activeLabel = document.createElement('div');
  activeLabel.className = 'oc-label';
  activeLabel.textContent = 'Skills activas en caliente';
  activeSection.appendChild(activeLabel);
  activeSkillsEl = document.createElement('div');
  activeSkillsEl.className = 'oc-chips';
  activeSection.appendChild(activeSkillsEl);
  root.appendChild(activeSection);

  mountSeparator(root);

  // Pinned Cold Vault skills
  const pinSection = document.createElement('div');
  pinSection.className = 'oc-section';
  const pinLabel = document.createElement('div');
  pinLabel.className = 'oc-label';
  pinLabel.textContent = 'Skills fijadas (Bóveda fría)';
  pinSection.appendChild(pinLabel);

  pinnedSkillsEl = document.createElement('div');
  pinnedSkillsEl.className = 'oc-chips';
  pinSection.appendChild(pinnedSkillsEl);

  const pinForm = document.createElement('div');
  pinForm.className = 'oc-inline-form';
  const pinInputWrap = document.createElement('div');
  pinFieldMount = mountTextField(pinInputWrap, {
    value: '',
    placeholder: 'Nombre de skill en ~/.agents/catalog/skills',
    onChange: (val) => {
      pinDraft = val;
      pinFieldMount.update({ value: val });
    },
  });
  pinForm.appendChild(pinInputWrap);
  const pinBtnWrap = document.createElement('div');
  pinBtnMount = mountButton(pinBtnWrap, {
    label: 'Fijar',
    variant: 'outline',
    size: 'sm',
    onClick: () => { void handlePin(); },
  });
  pinForm.appendChild(pinBtnWrap);
  pinSection.appendChild(pinForm);
  root.appendChild(pinSection);

  mountSeparator(root);

  // Auto-JIT tester
  const testSection = document.createElement('div');
  testSection.className = 'oc-section';
  const testLabel = document.createElement('div');
  testLabel.className = 'oc-label';
  testLabel.textContent = 'Probar enrutador Auto-JIT';
  testSection.appendChild(testLabel);

  const testForm = document.createElement('div');
  testForm.className = 'oc-inline-form';
  const testInputWrap = document.createElement('div');
  testFieldMount = mountTextField(testInputWrap, {
    value: '',
    placeholder: 'Ej: depurar emulador Android con ADB',
    onChange: (val) => {
      testDraft = val;
      testFieldMount.update({ value: val });
    },
  });
  testForm.appendChild(testInputWrap);
  const testBtnWrap = document.createElement('div');
  testBtnMount = mountButton(testBtnWrap, {
    label: 'Probar',
    variant: 'secondary',
    size: 'sm',
    onClick: () => { void handleTestRoute(); },
  });
  testForm.appendChild(testBtnWrap);
  testSection.appendChild(testForm);

  testResultEl = document.createElement('pre');
  testResultEl.className = 'oc-pre';
  testResultEl.hidden = true;
  testSection.appendChild(testResultEl);
  root.appendChild(testSection);
}

host.onDirectory((dir) => {
  currentDirectory = dir;
});

host.onReady((context) => {
  applyHostReady(context, document.documentElement);
  currentDirectory = context.directory;
  if (mounted) return;
  mounted = true;

  const loadingSpinner = mountSpinner(root, { label: 'Cargando perfiles...' });
  void serviceJson<RoutingSnapshot>('GET', '/api/state')
    .then((snapshot) => {
      loadingSpinner.dispose();
      buildUI();
      renderState(snapshot);
    })
    .catch((err) => {
      loadingSpinner.dispose();
      buildUI();
      showError(err instanceof Error ? err.message : String(err));
    });
});
