"""Deterministic brief post-processing: one-click publish links.

Appends an X post-intent link after every blockquote in the
"## Ready to publish" section, so publishing a draft is literally one click
(the composer opens pre-filled; threads get one link per tweet). Replies are
deliberately excluded — they must be posted under the target's tweet.
"""

import re
from urllib.parse import quote

READY_HEADER = "## Ready to publish"


def intent_url(text: str) -> str:
    return f"https://x.com/intent/post?text={quote(text, safe='')}"


def add_intent_links(markdown: str) -> str:
    out: list[str] = []
    buf: list[str] = []
    in_ready = False

    def flush():
        if not buf:
            return
        paragraphs, para = [], []
        for chunk in buf:
            if chunk:
                para.append(chunk)
            elif para:
                paragraphs.append(" ".join(para))
                para = []
        if para:
            paragraphs.append(" ".join(para))
        buf.clear()
        text = "\n\n".join(paragraphs).strip()
        if text:
            out.append("")  # blank line: without it, markdown renderers treat
            out.append(f"[→ post this]({intent_url(text)})")  # the link as a
            out.append("")  # lazy continuation of the blockquote above


    for line in markdown.split("\n"):
        stripped = line.strip()
        if stripped.startswith("[→ post this]("):
            continue  # drop stale links so reprocessing stays idempotent
        if in_ready and stripped.startswith(">"):
            out.append(line)
            buf.append(stripped[1:].strip())
            continue
        flush()
        if stripped.startswith("## "):
            in_ready = stripped == READY_HEADER
        out.append(line)
    flush()
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out))
