"""Reads and writes the engine's evolving state.

Strategy files (voice, positioning, playbook, experiments) are the system's
long-term memory. They are plain markdown, tracked in git — every evolution
the system makes is reviewable and revertable.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path
from string import Template

from growth.config import (
    ANALYTICS_DIR,
    BRIEFS_DIR,
    PROMPTS_DIR,
    PUBLISHED_DIR,
    STRATEGY_DIR,
    TWEETS_DIR,
)

FILE_BLOCK_RE = re.compile(
    r"<<<FILE:\s*(?P<path>[^>]+?)\s*>>>\n(?P<body>.*?)\n<<<END FILE>>>", re.DOTALL
)


def prompt(name: str, **kwargs) -> str:
    text = (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")
    return Template(text).safe_substitute(**kwargs)


def strategy(name: str) -> str:
    path = STRATEGY_DIR / f"{name}.md"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def write_strategy(name: str, content: str):
    (STRATEGY_DIR / f"{name}.md").write_text(content.rstrip() + "\n", encoding="utf-8")


def strategy_context() -> str:
    """The full editorial memory, injected into every stage."""
    sections = []
    for name in ("voice", "positioning", "playbook", "experiments"):
        body = strategy(name)
        if body:
            sections.append(f"### {name}.md\n{body}")
    return "\n\n".join(sections)


def brief_path(day: str) -> Path:
    BRIEFS_DIR.mkdir(parents=True, exist_ok=True)
    return BRIEFS_DIR / f"{day}.md"


def recent_briefs(today: date, days: int = 3) -> str:
    """Recent briefs so the system doesn't repeat itself day to day."""
    chunks = []
    for delta in range(1, days + 1):
        path = BRIEFS_DIR / f"{today - timedelta(days=delta)}.md"
        if path.exists():
            chunks.append(f"--- brief {path.stem} ---\n{path.read_text(encoding='utf-8')[:6000]}")
    return "\n\n".join(chunks) or "(no prior briefs)"


def published_log_path() -> Path:
    PUBLISHED_DIR.mkdir(parents=True, exist_ok=True)
    return PUBLISHED_DIR / "log.md"


def read_published(limit_chars: int = 12000) -> str:
    path = published_log_path()
    if not path.exists():
        return "(nothing logged as published yet)"
    return path.read_text(encoding="utf-8")[-limit_chars:]


def append_published(day: str, text: str):
    path = published_log_path()
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"\n## {day}\n\n{text.strip()}\n")


def read_analytics() -> str:
    """Concatenate X analytics CSV exports dropped into growth/data/analytics/."""
    if not ANALYTICS_DIR.exists():
        return ""
    chunks = []
    for path in sorted(ANALYTICS_DIR.glob("*.csv")):
        chunks.append(f"--- {path.name} ---\n{path.read_text(encoding='utf-8', errors='replace')[:40000]}")
    return "\n\n".join(chunks)


def read_tweet_archive() -> str:
    """Read the user's own tweets (X archive tweets.js, or plain .txt/.csv dumps)."""
    if not TWEETS_DIR.exists():
        return ""
    chunks = []
    for path in sorted(TWEETS_DIR.iterdir()):
        if path.suffix.lower() in (".js", ".json", ".txt", ".csv", ".md"):
            chunks.append(f"--- {path.name} ---\n{path.read_text(encoding='utf-8', errors='replace')[:120000]}")
    return "\n\n".join(chunks)


def apply_file_blocks(text: str) -> list[str]:
    """Apply <<<FILE: strategy/x.md>>> ... <<<END FILE>>> blocks from a model
    response to disk (restricted to the strategy directory). Returns the list
    of files written."""
    written = []
    for match in FILE_BLOCK_RE.finditer(text):
        rel = match.group("path").strip()
        name = Path(rel).name
        if Path(rel).parent.name != "strategy" or not name.endswith(".md"):
            continue
        write_strategy(name[:-3], match.group("body"))
        written.append(f"strategy/{name}")
    return written
