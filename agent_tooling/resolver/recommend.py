"""Deterministic, zero-LLM contextual recommender for ECC skills and subagents."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

# Deterministic task signal detectors (no LLM calls, bilingual EN + ES)
TASK_SIGNALS: dict[str, re.Pattern[str]] = {
    "missing_codebase_context": re.compile(r"\b(explore|explora|find|busca|where|dónde|search|unknown|locate|context|codebase|repo|repositorio)\b", re.I),
    "complex_orchestrated_task": re.compile(r"\b(architect|arquitectura|refactor|refactoriza|migrate|migra|multi|plan|planifica|orchestrat|phase|fase|design|diseña|system|sistema|roadmap)\b", re.I),
    "research_before_implementation": re.compile(r"\b(implement|implementa|build|construye|add|agrega|añade|create|crea|integrate|integra|update|actualiza|fix|arregla|corrige|library|librería|package|paquete|api)\b", re.I),
    "repeated_failure_no_progress": re.compile(r"\b(loop|retry|stuck|failing|still fails|debug|depura|crash|error|bug|falla|no funciona|roto|broken)\b", re.I),
    "code_review_or_qa": re.compile(r"\b(review|revisa|audit|audita|qa|verify|verifica|valida|regression|test|tests|pruebas|security|seguridad|check)\b", re.I),
    "git_commit_or_pr": re.compile(r"\b(commit|commits|conventional\s+commit|pull\s+request|merge|branch|rama|push|pr\b|actualiza\s+(nuestro\s+|el\s+)?repo|sube\s+cambios)\b", re.I),
    "planning_or_brainstorm": re.compile(r"\b(brainstorm|planifica|plan\s+de|writing\s+plan|task\s+breakdown|desglosa|propuesta\s+técnica|diseña\s+la\s+arquitectura)\b", re.I),
    "android_mobile": re.compile(r"\b(android|adb|apk|xapk|gradle|kotlin|flutter|expo|react\s+native|emulator|emulador|logcat|fastboot|redmi|samsung|xiaomi|celular|teléfono)\b", re.I),
    "backend_python": re.compile(r"\b(python|fastapi|pytest|django|pydantic|pip|venv|pyproject)\b", re.I),
    "frontend_ui": re.compile(r"\b(ui|frontend|react|next\.?js|vue|css|tailwind|component|componente|browser|layout|vite|html|dashboard|web)\b", re.I),
    "web_backend_api": re.compile(r"\b(server|servidor|endpoint|api|rest|graphql|express|node|middleware|route|ruta|cors|proxy|bff|env|\.env|puerto|port)\b", re.I),
    "gamedev_cpp": re.compile(r"\b(game|cpp|c\+\+|directx|renderdoc|pix|shader|fps|recomp|stutter|cmake|unreal|unity)\b", re.I),
    "reverse_engineering": re.compile(r"\b(reverse|binary|binario|decompile|descompila|apk|jadx|xex|disassemble|ghidra|frida)\b", re.I),
    "browser_navigation_or_interaction": re.compile(r"\b(navigate|navegar|browse|open\s+url|webpage|página|formulario|form|click|fill|scrape\s+dynamic|dinámic[oa]|snapshot|agent-browser)\b", re.I),
    "browser_devtools_debug": re.compile(r"\b(console\s+error|errores?\s+de\s+consola|network\s+traffic|tráfico\s+http|devtools|lighthouse|web\s+performance|rendimiento\s+web|har)\b", re.I),
    "browser_e2e_suite": re.compile(r"\b(e2e|playwright\s+test|regresiones?\s+automatizadas|automated\s+regression)\b", re.I),
}

# Action intent detector: distinguishes trivial informational queries from execution/project turns
ACTION_INTENT_RE = re.compile(
    r"\b(implement|implementa|build|construye|create|crea|edit|edita|modify|modifica|modificaciones|update|actualiza|"
    r"fix|arregla|corrige|repara|soluciona|cambia|ajusta|mejora|optimiza|levanta|reinicia|restart|"
    r"refactor|refactoriza|migrate|migra|integrate|integra|add|agrega|añade|delete|elimina|"
    r"commit|push|merge|pr\b|branch|rama|plan|planifica|brainstorm|architect|arquitectura|design|diseña|"
    r"debug|depura|test|tests|pruebas|qa|audit|audita|verify|verifica|valida|review|revisa|"
    r"ca[ií]do|no\s+arranca|no\s+funciona|falla|roto|broken|crash|"
    r"decompile|descompila|disassemble|navigate|navegar|scrape|playwright|e2e|devtools|install|instala|configura|configure)\b",
    re.I,
)

# Client surface capability matrix for skills & delegation
SURFACE_CAPABILITIES: dict[str, dict[str, Any]] = {
    "opencode:local": {"skills": True, "delegation": True, "status": "SUPPORTED"},
    "openchamber:opencode-runtime": {"skills": True, "delegation": True, "status": "SUPPORTED"},
    "codex:local": {"skills": True, "delegation": False, "status": "SUPPORTED"},
    "claude:code-local": {"skills": True, "delegation": True, "status": "SUPPORTED"},
    "claude:chat": {"skills": False, "delegation": False, "status": "MANUAL_ONLY"},
    "claude:cowork": {"skills": False, "delegation": False, "status": "MANUAL_ONLY"},
    "claude:code-cloud": {"skills": False, "delegation": False, "status": "UNSUPPORTED"},
    "antigravity:app": {"skills": True, "delegation": True, "status": "SUPPORTED"},
    "antigravity:ide": {"skills": True, "delegation": True, "status": "SUPPORTED"},
    "antigravity:cli": {"skills": True, "delegation": True, "status": "SUPPORTED"},
}


def load_recommendations_policy(tooling_root: Path) -> dict[str, Any]:
    path = tooling_root / "recommendations.yaml"
    if not path.exists():
        return {"schema_version": 1, "agent_skill_recommendations": {"defaults": {}, "agents": {}}}
    return yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}


def detect_signals(task: str) -> list[str]:
    if not task or not task.strip():
        return []
    return [name for name, pat in TASK_SIGNALS.items() if pat.search(task)]


def recommend(
    agent_id: str,
    task: str,
    client_target: str = "openchamber:opencode-runtime",
    project_profile: str = "core",
    tooling_root: Path | None = None,
    skills_root: Path | None = None,
    agent_permissions: dict[str, Any] | None = None,
    max_skills: int = 3,
    max_subagents: int = 2,
) -> dict[str, Any]:
    """Produce deterministic, explainable skill & subagent recommendations (0 LLM calls)."""
    home = Path.home()
    tl_root = tooling_root or (home / ".agents" / "tooling")
    sk_root = skills_root or (home / ".agents" / "skills")
    policy = load_recommendations_policy(tl_root)
    cfg = policy.get("agent_skill_recommendations", {})
    defaults = cfg.get("defaults", {})
    agents_cfg = cfg.get("agents", {})

    surface = SURFACE_CAPABILITIES.get(
        client_target, {"skills": False, "delegation": False, "status": "UNKNOWN"}
    )
    signals = detect_signals(task)

    # T01: Simple question in read-only 'ask' agent -> do not inject irrelevant editing/dev skills
    if agent_id in ("ask", "agent/ask.md") and not any(
        s in signals for s in ("missing_codebase_context", "code_review_or_qa")
    ):
        return {
            "agent": agent_id,
            "client_target": client_target,
            "surface_status": surface["status"],
            "project_profile": project_profile,
            "signals_detected": signals,
            "skills": [],
            "subagents": [],
            "note": "Simple query in read-only agent; zero skills injected to preserve minimal context.",
        }

    # Resolve agent rule entry (support both short name and rel path)
    norm_id = agent_id.replace("\\", "/")
    agent_rule = agents_cfg.get(norm_id) or agents_cfg.get(Path(norm_id).stem) or {}
    candidates = list(agent_rule.get("recommended", []))

    # Add profile-aware contextual suggestions (without overriding core/empty repo)
    if project_profile == "web" and "frontend_ui" in signals:
        candidates.append({"resource": "frontend-ui-engineering", "when": "frontend_ui", "policy": "RECOMMENDED"})
    if project_profile == "gamedev" and "gamedev_cpp" in signals:
        candidates.append({"resource": "gamedev-performance", "when": "gamedev_cpp", "policy": "RECOMMENDED"})
    if project_profile == "reverse" and "reverse_engineering" in signals:
        candidates.append({"resource": "reverse-engineer-anything", "when": "reverse_engineering", "policy": "RECOMMENDED"})
    if "code_review_or_qa" in signals:
        candidates.append({"resource": "security-review", "when": "code_review_or_qa", "policy": "RECOMMENDED"})
    # Intelligent browser-automation routing & escalation
    if "browser_devtools_debug" in signals:
        candidates.insert(0, {"resource": "browser-testing-with-devtools", "when": "browser_devtools_debug", "policy": "RECOMMENDED"})
    elif "browser_e2e_suite" in signals:
        candidates.insert(0, {"resource": "e2e-testing", "when": "browser_e2e_suite", "policy": "RECOMMENDED"})
    elif "browser_navigation_or_interaction" in signals:
        candidates.insert(0, {"resource": "agent-browser", "when": "browser_navigation_or_interaction", "policy": "RECOMMENDED"})

    # Deduplicate and evaluate each skill candidate
    seen: set[str] = set()
    skill_results: list[dict[str, Any]] = []
    for item in candidates:
        res_id = str(item.get("resource", ""))
        if not res_id or res_id in seen:
            continue
        seen.add(res_id)

        when = str(item.get("when", "always"))
        matched = (when == "always") or (when in signals)
        if not matched and signals:
            continue

        # Check physical availability in ~/.agents/skills/<name>/SKILL.md or catalog
        skill_name = res_id.split("/")[-1]
        in_shared = (sk_root / skill_name / "SKILL.md").exists()
        in_catalog = (home / ".agents" / "catalog" / "skills" / skill_name / "SKILL.md").exists()
        available = in_shared or in_catalog

        compatible = bool(surface["skills"])
        decision = str(item.get("policy", "RECOMMENDED")).upper()
        permission = "allow"

        if not compatible:
            decision = "BLOCKED"
            permission = "unsupported_surface"
        elif not available:
            decision = "OPTIONAL" if defaults.get("auto_install") is False else decision
            permission = "install_required"

        skill_results.append({
            "resource_id": res_id,
            "kind": "skill",
            "target_agent": agent_id,
            "client_target": client_target,
            "project_profile": project_profile,
            "decision": decision,
            "reason_code": when,
            "available": available,
            "compatible": compatible,
            "permission": permission,
            "confidence": "high" if matched else "medium",
            "load_now": False,
        })

    # Rank: compatible & available & matched first
    skill_results.sort(key=lambda x: (not x["compatible"], not x["available"], x["decision"] == "BLOCKED"))
    skill_results = skill_results[:max_skills]

    # Evaluate subagent recommendations respecting real allowlists!
    allowed_subagents: list[str] = []
    if agent_permissions and isinstance(agent_permissions.get("allowed_subagents"), list):
        allowed_subagents = list(agent_permissions["allowed_subagents"])
    elif isinstance(agent_rule.get("allowed_subagents"), list):
        allowed_subagents = list(agent_rule["allowed_subagents"])

    subagent_candidates: list[tuple[str, str]] = []
    if "missing_codebase_context" in signals:
        subagent_candidates.append(("code-explorer", "missing_codebase_context"))
    if "code_review_or_qa" in signals:
        subagent_candidates.append(("code-qa", "code_review_or_qa"))
    if "research_before_implementation" in signals or "repeated_failure_no_progress" in signals:
        subagent_candidates.append(("code-implementer", "implementation_or_fix"))
    if "complex_orchestrated_task" in signals or "gamedev_cpp" in signals:
        subagent_candidates.append(("code-specialist", "complex_domain_investigation"))

    subagent_results: list[dict[str, Any]] = []
    seen_sa: set[str] = set()
    for sa, reason in subagent_candidates:
        if sa in seen_sa:
            continue
        seen_sa.add(sa)
        inv_allowed = bool(surface["delegation"]) and (sa in allowed_subagents)
        subagent_results.append({
            "recommended_agent": sa,
            "reason_code": reason,
            "invocation_allowed": inv_allowed,
            "decision": "RECOMMENDED" if inv_allowed else "BLOCKED",
        })

    return {
        "agent": agent_id,
        "client_target": client_target,
        "surface_status": surface["status"],
        "project_profile": project_profile,
        "signals_detected": signals,
        "skills": skill_results,
        "subagents": subagent_results[:max_subagents],
    }


def detect_workspace_signals(workspace: Path | str | None) -> dict[str, Any]:
    """Shallow, fast (<10ms) workspace detector to infer project domain without scanning trees."""
    info: dict[str, Any] = {
        "has_workspace": False,
        "is_git": False,
        "inferred_profile": None,
        "markers": [],
    }
    if not workspace:
        return info
    ws = Path(workspace)
    if not ws.exists() or not ws.is_dir():
        return info
    info["has_workspace"] = True
    if (ws / ".git").exists():
        info["is_git"] = True
        info["markers"].append(".git")

    # Android / Mobile markers
    android_markers = [
        "AndroidManifest.xml",
        "build.gradle",
        "build.gradle.kts",
        "settings.gradle",
        "settings.gradle.kts",
        "app/build.gradle",
        "app/build.gradle.kts",
        "app/src/main/AndroidManifest.xml",
        "pubspec.yaml",
    ]
    for m in android_markers:
        if (ws / m).exists():
            info["markers"].append(m)
            info["inferred_profile"] = "android"
            break

    # Web / Frontend markers
    if (ws / "package.json").exists():
        info["markers"].append("package.json")
        if info["inferred_profile"] is None:
            try:
                pkg_txt = (ws / "package.json").read_text(encoding="utf-8", errors="ignore")[:4000].lower()
                if "expo" in pkg_txt or "react-native" in pkg_txt:
                    info["inferred_profile"] = "android"
                else:
                    info["inferred_profile"] = "web"
            except Exception:
                info["inferred_profile"] = "web"

    # Python markers
    for m in ("pyproject.toml", "requirements.txt", "setup.py"):
        if (ws / m).exists():
            info["markers"].append(m)
            if info["inferred_profile"] is None:
                info["inferred_profile"] = "core"
            break

    # GameDev / C++ markers
    if (ws / "CMakeLists.txt").exists() or any(ws.glob("*.uproject")):
        info["markers"].append("cpp/gamedev")
        if info["inferred_profile"] is None:
            info["inferred_profile"] = "gamedev"

    return info


def auto_route_turn(
    task: str,
    workspace: Path | str | None = None,
    client_target: str = "openchamber:opencode-runtime",
    agent_id: str = "openagent",
    max_skills: int = 4,
    already_injected: list[str] | None = None,
    home: Path | None = None,
) -> dict[str, Any]:
    """Progressive Auto-JIT skill router for a single turn (0 LLM calls).

    - Respects ~/.agents/tooling/state/routing-mode.json (auto vs manual + pinned_skills).
    - Keeps trivial informational queries at 0 injected skills.
    - Mixes Cold Vault skills across profiles without mutating global ~/.agents/skills.
    - Skips any skill already active in ~/.agents/skills or already injected in the session.
    """
    from agent_tooling.pmb_preload import preload_pmb_context
    from agent_tooling.profile_switcher import BASELINE_ALWAYS_ON_MCPS, _load_profile_mcps
    from agent_tooling.routing_mode import get_routing_mode

    h = home or Path.home()
    hot_dir = h / ".agents" / "skills"
    cold_dir = h / ".agents" / "catalog" / "skills"
    profiles_dir = h / ".agents" / "tooling" / "profiles"

    mode_state = get_routing_mode(h)
    mode = mode_state.get("mode", "auto")
    pinned = list(mode_state.get("pinned_skills", []))
    active_hot = {d.name for d in hot_dir.iterdir() if d.is_dir()} if hot_dir.exists() else set()
    prior_injected = set(already_injected or [])

    ws_info = detect_workspace_signals(workspace)
    signals = detect_signals(task)
    has_action = bool(ACTION_INTENT_RE.search(task or ""))
    pmb_info = preload_pmb_context(task, home=h)
    inferred_prof = ws_info.get("inferred_profile") or ("core-lean" if not has_action else "core")
    rec_mcps = list(BASELINE_ALWAYS_ON_MCPS)
    if inferred_prof not in ("core-lean", "core"):
        for m in _load_profile_mcps(profiles_dir, inferred_prof):
            if m not in rec_mcps:
                rec_mcps.append(m)

    base_result: dict[str, Any] = {
        "mode": mode,
        "active_profile": mode_state.get("active_profile_state", {}).get("active_profile", "core-lean"),
        "workspace": ws_info,
        "signals_detected": signals,
        "has_action_intent": has_action,
        "inferred_profile": inferred_prof,
        "recommended_mcps": rec_mcps,
        "inject_skills": [],
        "pmb_preload": pmb_info,
        "prompt_block": "",
    }

    if mode == "manual":
        base_result["note"] = f"Manual mode active (profile={mode_state.get('manual_profile')}); auto-JIT skipped."
        if pmb_info.get("prompt_block"):
            base_result["prompt_block"] = str(pmb_info["prompt_block"])
        return base_result

    # Trivial / informational prompt: inject nothing (unless user explicitly pinned skills not yet active/injected)
    candidates: list[tuple[str, str]] = []
    for p in pinned:
        candidates.append((p, "user_pinned"))

    if has_action:
        # Git / Commit / Repo update
        if "git_commit_or_pr" in signals:
            candidates.append(("conventional-commits", "git_commit_or_pr"))

        # Planning / Architecture / Multi-step implementation
        if "planning_or_brainstorm" in signals:
            candidates.append(("planning-and-task-breakdown", "planning_or_brainstorm"))
            candidates.append(("brainstorming", "planning_or_brainstorm"))
        elif "complex_orchestrated_task" in signals or (
            "research_before_implementation" in signals and ws_info.get("has_workspace")
        ):
            candidates.append(("planning-and-task-breakdown", "implementation_planning"))

        # Domain-specific skills (can mix across profiles!)
        if "android_mobile" in signals or ws_info.get("inferred_profile") == "android":
            if "android_mobile" in signals or "research_before_implementation" in signals or "repeated_failure_no_progress" in signals:
                candidates.append(("android", "android_mobile"))
                if re.search(r"\b(gradle|apk|build|compile|compila)\b", task or "", re.I):
                    candidates.append(("android-build", "android_build"))
                if re.search(r"\b(fastboot|bootloader|flash)\b", task or "", re.I):
                    candidates.append(("android-fastboot", "android_fastboot"))

        if "frontend_ui" in signals or "web_backend_api" in signals or ws_info.get("inferred_profile") == "web":
            if "frontend_ui" in signals:
                candidates.append(("frontend-ui-engineering", "frontend_ui"))
            if "web_backend_api" in signals:
                candidates.append(("api-and-interface-design", "web_backend_api"))
            elif ws_info.get("inferred_profile") == "web" and "frontend_ui" not in signals:
                candidates.append(("api-and-interface-design", "web_workspace"))
            if re.search(r"\breact|next\.?js\b", task or "", re.I):
                candidates.append(("react-patterns", "frontend_ui"))

        if "backend_python" in signals:
            candidates.append(("modern-python", "backend_python"))
            if re.search(r"\bfastapi\b", task or "", re.I):
                candidates.append(("fastapi-patterns", "backend_python"))

        if "gamedev_cpp" in signals or ws_info.get("inferred_profile") == "gamedev":
            if "gamedev_cpp" in signals:
                candidates.append(("gamedev-performance", "gamedev_cpp"))

        if "reverse_engineering" in signals:
            candidates.append(("reverse-engineer-anything", "reverse_engineering"))

        # Browser escalation
        if "browser_devtools_debug" in signals:
            candidates.append(("browser-testing-with-devtools", "browser_devtools_debug"))
        elif "browser_e2e_suite" in signals:
            candidates.append(("e2e-testing", "browser_e2e_suite"))
        elif "browser_navigation_or_interaction" in signals:
            candidates.append(("agent-browser", "browser_navigation_or_interaction"))

        # QA / Security
        if "code_review_or_qa" in signals:
            if re.search(r"\b(security|seguridad|owasp|audit|audita)\b", task or "", re.I):
                candidates.append(("security-review", "security_audit"))
            candidates.append(("code-review-and-quality", "code_review_or_qa"))

        if "repeated_failure_no_progress" in signals:
            candidates.append(("systematic-debugging", "debugging"))

    # Filter: must exist in Cold Vault, NOT already active in ~/.agents/skills, NOT already injected
    selected: list[dict[str, str]] = []
    seen: set[str] = set()
    for skill_name, reason in candidates:
        if skill_name in seen or skill_name in active_hot or skill_name in prior_injected:
            continue
        skill_md = cold_dir / skill_name / "SKILL.md"
        if not skill_md.exists():
            continue
        seen.add(skill_name)
        selected.append({
            "name": skill_name,
            "reason": reason,
            "skill_path": str(skill_md),
        })
        if len(selected) >= max_skills:
            break

    base_result["inject_skills"] = selected
    blocks: list[str] = []
    if selected:
        lines = [
            "[auto-jit] Mode=auto detected task-specific Cold Vault skills not preloaded in core-lean.",
            "Read and apply these SKILL.md files before executing if relevant to this turn:",
        ]
        for s in selected:
            lines.append(f"- {s['name']} ({s['reason']}): {s['skill_path']}")
        blocks.append("\n".join(lines))

    if pmb_info.get("prompt_block"):
        blocks.append(str(pmb_info["prompt_block"]))

    if blocks:
        base_result["prompt_block"] = "\n\n".join(blocks)
    else:
        base_result["note"] = (
            "Trivial/informational turn; 0 JIT skills injected."
            if not has_action
            else "All relevant skills are already active or injected; 0 extra JIT skills needed."
        )

    return base_result
