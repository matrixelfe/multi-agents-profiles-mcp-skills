"""Unit tests for Auto-JIT skill routing and persistent routing mode state."""
from __future__ import annotations

from pathlib import Path

from agent_tooling.resolver.recommend import auto_route_turn, detect_workspace_signals
from agent_tooling.routing_mode import get_routing_mode, pin_skill, set_routing_mode, unpin_skill


def _setup_fake_home(tmp_path: Path) -> Path:
    hot = tmp_path / ".agents" / "skills"
    cold = tmp_path / ".agents" / "catalog" / "skills"
    profiles = tmp_path / ".agents" / "tooling" / "profiles"
    hot.mkdir(parents=True)
    cold.mkdir(parents=True)
    profiles.mkdir(parents=True)

    # Seed core-lean active skills
    for sk in ("pmb-memory", "agent-browser", "find-skills", "verification-before-completion"):
        (hot / sk).mkdir()
        (hot / sk / "SKILL.md").write_text(f"# {sk}\n", encoding="utf-8")
        (cold / sk).mkdir()
        (cold / sk / "SKILL.md").write_text(f"# {sk}\n", encoding="utf-8")

    # Seed Cold Vault only skills
    for sk in ("conventional-commits", "planning-and-task-breakdown", "brainstorming", "android", "frontend-ui-engineering"):
        (cold / sk).mkdir(exist_ok=True)
        (cold / sk / "SKILL.md").write_text(f"# {sk}\n", encoding="utf-8")

    (profiles / "core-lean.yaml").write_text(
        "profile: core-lean\nskills:\n  - pmb-memory\n  - agent-browser\n  - find-skills\n  - verification-before-completion\n",
        encoding="utf-8",
    )
    (profiles / "android.yaml").write_text("name: android\nskills:\n  - android\n", encoding="utf-8")
    return tmp_path


def test_trivial_query_injects_zero_skills(tmp_path: Path) -> None:
    home = _setup_fake_home(tmp_path)
    res = auto_route_turn(
        task="listame los cinco repositorios mas exitosos sobre Android ADB",
        workspace=None,
        home=home,
    )
    assert res["mode"] == "auto"
    assert res["has_action_intent"] is False
    assert res["inject_skills"] == []
    assert res["prompt_block"] == ""


def test_android_implementation_and_commit_injects_mixed_cold_vault_skills(tmp_path: Path) -> None:
    home = _setup_fake_home(tmp_path)
    ws = tmp_path / "android-app"
    ws.mkdir()
    (ws / "build.gradle").write_text("", encoding="utf-8")
    (ws / ".git").mkdir()

    ws_info = detect_workspace_signals(ws)
    assert ws_info["inferred_profile"] == "android"
    assert ws_info["is_git"] is True

    res = auto_route_turn(
        task="Utiliza e implementa la mejor libreria de Android ADB y actualiza nuestro repo con commit",
        workspace=ws,
        home=home,
    )
    names = [s["name"] for s in res["inject_skills"]]
    assert "conventional-commits" in names
    assert "planning-and-task-breakdown" in names
    assert "android" in names
    assert "[auto-jit]" in res["prompt_block"]

    # Turn 2 deduplication
    res2 = auto_route_turn(
        task="Ahora haz commit de los cambios de Android ADB",
        workspace=ws,
        already_injected=names,
        home=home,
    )
    assert res2["inject_skills"] == []


def test_manual_mode_and_pin_unpin(tmp_path: Path) -> None:
    home = _setup_fake_home(tmp_path)
    pin_skill("brainstorming", home=home)
    r_pin = auto_route_turn(task="hola", home=home)
    assert [s["name"] for s in r_pin["inject_skills"]] == ["brainstorming"]

    unpin_skill("brainstorming", home=home)
    r_unpin = auto_route_turn(task="hola", home=home)
    assert r_unpin["inject_skills"] == []

    set_routing_mode("manual", profile="core-lean", home=home, apply_profile_switch=False)
    st = get_routing_mode(home=home)
    assert st["mode"] == "manual"
    r_manual = auto_route_turn(task="implementa android adb y haz commit", home=home)
    assert r_manual["inject_skills"] == []


def test_pmb_preload_recent_and_topic_and_trivial(tmp_path: Path) -> None:
    import sqlite3
    from agent_tooling.pmb_preload import preload_pmb_context

    home = _setup_fake_home(tmp_path)
    ws_dir = home / ".pmb" / "workspaces" / "personal"
    ws_dir.mkdir(parents=True)
    db = ws_dir / "events.sqlite"
    con = sqlite3.connect(db)
    con.execute(
        "CREATE TABLE events (id INTEGER PRIMARY KEY, ulid TEXT, workspace_id TEXT, "
        "event_type TEXT, content TEXT, metadata_json TEXT, timestamp REAL, "
        "importance REAL, archived_at REAL)"
    )
    con.execute(
        "INSERT INTO events VALUES (1,'u1','personal','activity',"
        "'2026-12-13 | multi-agents | Completed Auto-JIT optimization commit 1468c0d','{}',1797193625.0,0.9,NULL)"
    )
    con.execute(
        "INSERT INTO events VALUES (2,'u2','personal','activity',"
        "'2026-12-13 | Redmi A2 | Installed TikTok Lite 43.5.3 via ADB','{}',1797176290.0,0.8,NULL)"
    )
    con.commit()
    con.close()

    # 1. Trivial greeting -> not triggered
    r0 = preload_pmb_context("hola como estas", home=home)
    assert r0["triggered"] is False and r0["prompt_block"] == ""

    # 2. Recent work -> returns chronological latest first
    r1 = preload_pmb_context("¿Cuál es el último trabajo interesante que hemos hecho hoy día?", home=home)
    assert r1["triggered"] is True
    assert "1468c0d" in r1["items"][0]["content"]
    assert "[pmb-preload]" in r1["prompt_block"]

    # 3. Specific topic -> ranks Redmi A2 first
    r2 = preload_pmb_context("¿Qué pasó con Redmi A2 y TikTok Lite?", home=home)
    assert r2["triggered"] is True
    assert "Redmi A2" in r2["items"][0]["content"]


def test_profile_switcher_syncs_opencode_mcps(tmp_path: Path):
    import json
    from agent_tooling.profile_switcher import switch_active_profile

    home = _setup_fake_home(tmp_path)
    (home / ".agents" / "tooling" / "profiles" / "web.yaml").write_text(
        "name: web\nmcp_servers:\n  - edge-devtools\n  - scrapling\nskills:\n  - frontend-ui-engineering\n",
        encoding="utf-8",
    )
    oc_dir = home / ".config" / "opencode"
    oc_dir.mkdir(parents=True, exist_ok=True)
    oc_json = oc_dir / "opencode.json"
    oc_json.write_text(
        json.dumps(
            {
                "mcp": {
                    "servers": {
                        "pmb-shared": {"type": "remote", "url": "http://127.0.0.1:8765/mcp", "disabled": True},
                        "codegraph": {"type": "local", "command": ["codegraph", "serve", "--mcp"], "disabled": True},
                        "code-mode": {"type": "local", "command": ["mcp-bridge.cmd"], "disabled": True},
                        "edge-devtools": {"type": "local", "command": ["npx", "-y", "edge-devtools-mcp"], "disabled": True},
                        "scrapling": {"type": "local", "command": ["scrapling-mcp"], "disabled": True},
                        "rea": {"type": "local", "command": ["node", "rea.mjs"], "disabled": False},
                    }
                }
            }
        ),
        encoding="utf-8",
    )

    # Default switch_active_profile must NOT mutate opencode.json (preserves manual MCP toggles)
    res_default = switch_active_profile("core-lean", home=home)
    assert res_default["mcp_sync"]["updated"] is False
    assert res_default["mcp_sync"]["skipped"] is True

    # Opt-in sync_mcps=True: core-lean enables baseline MCPs and disables specialized ones (including rea)
    res_lean = switch_active_profile("core-lean", home=home, sync_mcps=True)
    assert res_lean["mcp_sync"]["updated"] is True
    assert res_lean["mcp_sync"]["enabled"] == ["code-mode", "codegraph", "pmb-shared"]
    assert "rea" in res_lean["mcp_sync"]["disabled"]

    # Opt-in sync_mcps=True: web keeps baseline MCPs + enables web MCPs, keeping rea disabled
    res_web = switch_active_profile("web", home=home, sync_mcps=True)
    assert res_web["mcp_sync"]["updated"] is True
    assert set(res_web["mcp_sync"]["enabled"]) == {"pmb-shared", "codegraph", "code-mode", "edge-devtools", "scrapling"}
    assert "rea" in res_web["mcp_sync"]["disabled"]


def test_auto_route_web_workspace_spanish_server_task(tmp_path: Path):
    home = _setup_fake_home(tmp_path)
    cold = home / ".agents" / "catalog" / "skills" / "api-and-interface-design"
    cold.mkdir(parents=True, exist_ok=True)
    (cold / "SKILL.md").write_text("# api-and-interface-design\n", encoding="utf-8")

    ws = tmp_path / "web-xuper"
    ws.mkdir()
    (ws / ".git").mkdir()
    (ws / "package.json").write_text('{"name":"web-xuper"}', encoding="utf-8")

    res = auto_route_turn("El servidor está caído, revisa el endpoint y actualiza .env", workspace=ws, home=home)
    assert res["has_action_intent"] is True
    assert res["inferred_profile"] == "web"
    assert "codegraph" in res["recommended_mcps"]
    assert "code-mode" in res["recommended_mcps"]
    assert "pmb-shared" in res["recommended_mcps"]
    names = [s["name"] for s in res["inject_skills"]]
    assert "api-and-interface-design" in names


