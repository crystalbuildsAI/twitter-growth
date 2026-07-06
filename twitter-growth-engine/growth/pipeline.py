"""Claude API stage runner for the growth engine.

Every stage is a single Messages API call. Research stages get the
server-side web search + web fetch tools so all facts come from live
sources, never from model memory.
"""

from __future__ import annotations

import logging

import anthropic

from growth.config import DEFAULT_MODEL

logger = logging.getLogger("growth.pipeline")

MAX_CONTINUATIONS = 8

WEB_TOOLS = [
    {"type": "web_search_20260209", "name": "web_search", "max_uses": 15},
    {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 10},
]

BASE_SYSTEM = """\
You are the editorial brain of an autonomous Twitter/X growth system. You work
for one person and your job is to compound their influence, credibility, and
audience in AI, technology, startups, and venture capital over years — not to
chase daily virality.

Non-negotiable editorial standards:
- Quality over quantity. One non-obvious true thing beats five obvious ones.
- Originality over trends. If every account will say it today, it is not worth saying.
- Long-term reputation over short-term engagement. Nothing that ages badly.
- Numbers over adjectives. Primary sources over aggregators. Specific over general.
- Never: hashtags, engagement bait, "🧵 THREAD", hype, sycophancy, LinkedIn-brain.

The operator's evolving strategy files follow. Treat them as memory and
constitution — the voice you write in, the pillars you build on, and the
lessons already learned:

$strategy
"""


class Pipeline:
    def __init__(self, api_key: str | None = None, model: str = DEFAULT_MODEL):
        kwargs = {"max_retries": 4}
        if api_key:
            kwargs["api_key"] = api_key
        self.client = anthropic.Anthropic(**kwargs)
        self.model = model

    def run(
        self,
        user_prompt: str,
        *,
        strategy: str = "",
        web: bool = False,
        max_tokens: int = 24000,
        label: str = "stage",
    ) -> str:
        system = BASE_SYSTEM.replace("$strategy", strategy or "(no strategy files yet)")
        messages = [{"role": "user", "content": user_prompt}]
        kwargs: dict = dict(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            thinking={"type": "adaptive"},
            messages=messages,
        )
        if web:
            kwargs["tools"] = WEB_TOOLS

        logger.info("stage %s: running (web=%s)", label, web)
        response = None
        for attempt in range(MAX_CONTINUATIONS):
            with self.client.messages.stream(**kwargs) as stream:
                response = stream.get_final_message()
            if response.stop_reason == "pause_turn":
                logger.info("stage %s: pause_turn, continuing (%d)", label, attempt + 1)
                kwargs["messages"] = [
                    messages[0],
                    {"role": "assistant", "content": response.content},
                ]
                continue
            break

        if response.stop_reason == "refusal":
            raise RuntimeError(f"stage {label}: model declined the request")
        if response.stop_reason == "max_tokens":
            logger.warning("stage %s: hit max_tokens, output may be truncated", label)

        text = "\n".join(b.text for b in response.content if b.type == "text").strip()
        logger.info(
            "stage %s: done (%d chars, %d output tokens)",
            label, len(text), response.usage.output_tokens,
        )
        return text
