"""Ultra-fast (<5ms), read-only PMB context preloader for memory/cross-client queries.

Queries ~/.pmb/workspaces/<workspace>/events.sqlite in SQLite read-only mode (`mode=ro`)
so OpenCode/OpenChamber and Antigravity hooks can inject compact shared memory (~250-400 tokens)
in 0 MCP tool calls when the user asks about recent or prior work, while staying 100% silent
(0 tokens, 0 disk reads) on trivial greetings and normal non-memory turns.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MEMORY_QUERY_RE = re.compile(
    r"\b("
    r"últim[oa]\s+trabajo|ultimo\s+trabajo|trabajo\s+m[aá]s\s+reciente|trabajos?\s+recientes?|"
    r"qué\s+hicimos|que\s+hicimos|qué\s+hemos\s+hecho|que\s+hemos\s+hecho|hemos\s+hecho|"
    r"recuerdas|te\s+acuerdas|memoria|pmb|otra\s+sesi[oó]n|en\s+qu[eé]\s+quedamos|en\s+que\s+quedamos|"
    r"historial|decisi[oó]n\s+anterior|qu[eé]\s+pas[oó]\s+con|que\s+paso\s+con|"
    r"antigravity|codex|openchamber|"
    r"last\s+work|most\s+recent\s+work|recent\s+activity|what\s+did\s+we\s+do|"
    r"remember|previous\s+session|cross[- ]client|shared\s+memory"
    r")\b",
    re.I,
)

RECENCY_QUERY_RE = re.compile(
    r"\b(últim[oa]|ultimo|reciente|hoy|ayer|quedamos|last|recent|latest|today|yesterday)\b",
    re.I,
)

STOPWORDS = {
    # Spanish
    "el", "la", "los", "las", "un", "una", "unos", "unas", "de", "del", "en", "con", "por", "para",
    "que", "qué", "cual", "cuál", "como", "cómo", "donde", "dónde", "cuando", "cuándo", "quien",
    "es", "son", "fue", "fueron", "ha", "han", "hemos", "hecho", "hicimos", "hacer", "haciendo",
    "este", "esta", "estos", "estas", "ese", "esa", "eso", "mas", "más", "muy", "todo", "todos",
    "ultimo", "último", "ultima", "última", "reciente", "recientes", "trabajo", "trabajos",
    "interesante", "hoy", "dia", "día", "ayer", "sobre", "entre", "diferentes", "nuestro", "nuestra",
    "memoria", "sesion", "sesión", "sabes", "recuerdas", "acuerdas", "paso", "pasó", "aca", "acá",
    # English
    "the", "and", "for", "with", "that", "this", "from", "what", "which", "where", "when", "who",
    "have", "has", "did", "done", "was", "were", "are", "our", "your", "about", "into", "between",
    "last", "most", "recent", "latest", "work", "today", "yesterday", "remember", "memory", "session",
    "interesting", "cross", "client",
}


def is_memory_query(task: str) -> bool:
    return bool(task and MEMORY_QUERY_RE.search(task))


def _extract_keywords(task: str) -> list[str]:
    tokens = re.findall(r"[a-zA-Z0-9_\-\.]{3,}", (task or "").lower())
    out: list[str] = []
    seen: set[str] = set()
    for t in tokens:
        t_clean = t.strip(".-_")
        if len(t_clean) < 3 or t_clean in STOPWORDS or t_clean in seen:
            continue
        seen.add(t_clean)
        out.append(t_clean)
    return out[:8]


def _resolve_workspace(home: Path, workspace: str | None = None) -> str:
    if workspace:
        return workspace
    cw = home / ".pmb" / "current_workspace"
    if cw.exists():
        try:
            val = cw.read_text(encoding="utf-8", errors="ignore").strip()
            if val:
                return val
        except Exception:
            pass
    return "personal"


def _fmt_ts(ts: float | None) -> str:
    if not ts:
        return "unknown"
    try:
        dt = datetime.fromtimestamp(float(ts), tz=timezone.utc).astimezone()
        return dt.strftime("%Y-%m-%d %H:%M")
    except Exception:
        return "unknown"


def _truncate(text: str, limit: int = 240) -> str:
    flat = re.sub(r"\s+", " ", (text or "").strip())
    if len(flat) <= limit:
        return flat
    return flat[: limit - 3].rstrip() + "..."


def preload_pmb_context(
    task: str,
    home: Path | None = None,
    workspace: str | None = None,
    max_items: int = 5,
    max_chars_per_item: int = 240,
) -> dict[str, Any]:
    """Return compact preloaded PMB memory block for memory/cross-client queries (0 LLM calls)."""
    if not is_memory_query(task):
        return {"triggered": False, "items": [], "prompt_block": ""}

    h = home or Path.home()
    ws = _resolve_workspace(h, workspace)
    db_path = h / ".pmb" / "workspaces" / ws / "events.sqlite"
    if not db_path.exists():
        return {
            "triggered": True,
            "workspace": ws,
            "items": [],
            "prompt_block": (
                "[pmb-recall] The user is asking about prior/cross-client work. "
                "Call `pmb-shared.session_brief` or `pmb-shared.recall` FIRST (skip `ctx_search`/`context-mode`)."
            ),
        }

    keywords = _extract_keywords(task)
    prefer_recent = bool(RECENCY_QUERY_RE.search(task or "")) or len(keywords) == 0

    rows: list[tuple[str, str, float, float, str]] = []
    try:
        con = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True, timeout=0.5)
        try:
            cur = con.execute(
                "SELECT ulid, event_type, timestamp, COALESCE(importance, 0.5), content "
                "FROM events WHERE archived_at IS NULL "
                "ORDER BY timestamp DESC LIMIT 120"
            )
            rows = cur.fetchall()
        finally:
            con.close()
    except Exception:
        return {
            "triggered": True,
            "workspace": ws,
            "items": [],
            "prompt_block": (
                "[pmb-recall] The user is asking about prior/cross-client work. "
                "Call `pmb-shared.session_brief` or `pmb-shared.recall` FIRST (skip `ctx_search`/`context-mode`)."
            ),
        }

    if not rows:
        return {"triggered": True, "workspace": ws, "items": [], "prompt_block": ""}

    selected: list[dict[str, Any]] = []
    if prefer_recent and len(keywords) <= 2:
        # Prioritize recent activity/milestone/fact events chronologically
        activity_rows = [r for r in rows if r[1] in ("activity", "milestone", "fact")]
        chosen = (activity_rows or rows)[:max_items]
        for ulid, etype, ts, imp, content in chosen:
            selected.append({
                "ulid": ulid,
                "event_type": etype,
                "when": _fmt_ts(ts),
                "content": _truncate(content, max_chars_per_item),
            })
    else:
        # Topic-focused lexical scoring + recency tie-breaker
        scored: list[tuple[float, tuple[str, str, float, float, str]]] = []
        for idx, r in enumerate(rows):
            ulid, etype, ts, imp, content = r
            low = (content or "").lower()
            hits = sum(1 for kw in keywords if kw in low)
            if hits == 0 and not prefer_recent:
                continue
            recency_bonus = max(0.0, 1.0 - (idx / 120.0)) * (1.2 if prefer_recent else 0.4)
            type_bonus = 0.35 if etype in ("activity", "milestone") else 0.15
            score = hits * 2.0 + recency_bonus + type_bonus + float(imp or 0.5) * 0.2
            scored.append((score, r))
        scored.sort(key=lambda x: x[0], reverse=True)
        chosen = [r for _, r in scored[:max_items]]
        if not chosen:
            chosen = rows[:max_items]
        for ulid, etype, ts, imp, content in chosen:
            selected.append({
                "ulid": ulid,
                "event_type": etype,
                "when": _fmt_ts(ts),
                "content": _truncate(content, max_chars_per_item),
            })

    lines = [
        f"[pmb-preload] Shared PMB memory (workspace={ws}, preloaded locally in 0 tool calls):",
    ]
    for it in selected:
        lines.append(f"- [{it['when']} | {it['event_type']}] {it['content']}")
    lines.append(
        "Answer directly from this preloaded PMB context if sufficient. "
        "Do NOT run ctx_resume/ctx_batch/ctx_search or exploratory scripts. "
        "Only call `pmb-shared.recall` if the user needs deeper details not shown above."
    )

    return {
        "triggered": True,
        "workspace": ws,
        "keywords": keywords,
        "items": selected,
        "prompt_block": "\n".join(lines),
    }
