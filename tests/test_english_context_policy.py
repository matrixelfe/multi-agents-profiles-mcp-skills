from pathlib import Path
import re

REPO_ROOT = Path(__file__).resolve().parent.parent

SPANISH_PATTERN = re.compile(
    r"[áéíóúñÁÉÍÓÚÑ¿¡]|\b(instálame|instalame|formato basado|cambios de este proyecto|por única y primera vez)\b",
    re.IGNORECASE,
)

SECRET_PATTERN = re.compile(
    r"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{20,}|AIza[0-9A-Za-z\-_]{20,})"
)

POLICY_FILES = [
    REPO_ROOT / "AGENTS.md",
    REPO_ROOT / "skills" / "project-docs" / "SKILL.md",
    REPO_ROOT / "skills" / "custom" / "project-docs" / "SKILL.md",
    REPO_ROOT / "skills" / "project-changelog" / "SKILL.md",
    REPO_ROOT / "skills" / "custom" / "project-changelog" / "SKILL.md",
    REPO_ROOT / "skills" / "pmb-memory" / "SKILL.md",
]


def test_agents_md_enforces_english_only_context_policy():
    text = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "English-Only Context, Config & Maintenance Policy" in text
    assert "concise technical English" in text


def test_doc_and_memory_skills_enforce_concise_english():
    for rel in [
        "skills/project-docs/SKILL.md",
        "skills/custom/project-docs/SKILL.md",
        "skills/project-changelog/SKILL.md",
        "skills/custom/project-changelog/SKILL.md",
        "skills/pmb-memory/SKILL.md",
    ]:
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "concise technical English" in text, f"Missing English policy in {rel}"


def test_policy_and_skill_files_contain_no_spanish_or_secrets():
    for path in POLICY_FILES:
        text = path.read_text(encoding="utf-8")
        assert not SPANISH_PATTERN.search(text), f"Spanish text found in {path.relative_to(REPO_ROOT)}"
        assert not SECRET_PATTERN.search(text), f"Potential secret found in {path.relative_to(REPO_ROOT)}"
