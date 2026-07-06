"""Growth engine CLI.

Commands:
  brief          — full daily run: live research → digest → angles → drafts →
                   red-team → replies → publish-ready brief in growth/briefs/
  retro          — learn from performance: reads X analytics CSVs + published
                   log, updates playbook.md / experiments.md, writes a retro
  voice          — calibrate voice.md from your own tweet archive
  log-published  — record what you actually published (feeds the retro loop)
  doctor         — check the engine is ready to run
"""

from __future__ import annotations

import logging
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from zoneinfo import ZoneInfo

import click

from growth import state
from growth.config import ANALYTICS_DIR, TWEETS_DIR, load_growth_config
from growth.links import add_intent_links
from growth.pipeline import Pipeline

logger = logging.getLogger("growth")

BEATS = {
    "ai-frontier": (
        "The AI frontier: model releases, research breakthroughs, AI lab news "
        "(OpenAI, Anthropic, Google DeepMind, Meta, xAI, Mistral, DeepSeek, "
        "Qwen/Alibaba, Moonshot), agent products, open-source AI, inference "
        "economics, GPUs and compute."
    ),
    "startups-vc": (
        "Startups and venture capital: notable funding rounds, new funds, "
        "YC and accelerator news, launches and shutdowns, IPOs and M&A, "
        "valuation shifts, what top VCs are writing and arguing about."
    ),
    "discourse": (
        "The live debates on tech/AI Twitter-X and Hacker News right now: what "
        "arguments are raging, what essays and papers everyone is discussing, "
        "what narratives are forming or collapsing."
    ),
    "weak-signals": (
        "Under-the-radar signals that will matter in 3-6 months but are NOT "
        "yet mainstream: quiet-but-important releases, regulatory filings, "
        "hiring patterns, niche research-community buzz, GitHub trending, "
        "second-order effects of big news that everyone is missing."
    ),
}

MIN_BEATS_FOR_BRIEF = 2


def _setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(message)s",
        datefmt="%H:%M:%S",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)


def _pipeline() -> tuple[Pipeline, dict]:
    cfg = load_growth_config()
    return Pipeline(api_key=cfg.get("api_key"), model=cfg["model"]), cfg


def _today(cfg: dict) -> date:
    """Today in the operator's timezone (CI runs in UTC — 22:00 UTC is
    already tomorrow morning in Asia)."""
    try:
        return datetime.now(ZoneInfo(cfg.get("timezone") or "Asia/Shanghai")).date()
    except Exception:
        return date.today()


def _require_api_key(cfg: dict):
    """The API pipeline needs a key. Fail early with an actionable message
    instead of surfacing an auth error deep inside the research fan-out."""
    if cfg.get("api_key") or os.environ.get("ANTHROPIC_API_KEY"):
        return
    raise click.ClickException(
        "no Anthropic API key found. Either:\n"
        "  • set one — `export ANTHROPIC_API_KEY=sk-ant-...` or put it in "
        "config.yaml under ai.api_key, then re-run; or\n"
        "  • run this inside Cursor / Claude Code and ask for the `/growth` "
        "skill — Claude becomes the engine and needs no key."
    )


@click.group(help=__doc__)
def cli():
    _setup_logging()


@cli.command()
@click.option("--date", "day", default=None, help="Brief date (YYYY-MM-DD), default today.")
def brief(day):
    """Run the full daily pipeline and write growth/briefs/<date>.md."""
    pipe, cfg = _pipeline()
    _require_api_key(cfg)
    today = date.fromisoformat(day) if day else _today(cfg)
    day = str(today)
    beats = cfg.get("beats") or BEATS
    if not isinstance(beats, dict) or not beats:
        raise click.ClickException(
            "growth.beats in config.yaml must be a non-empty mapping of "
            "beat-name → description"
        )
    strategy = state.strategy_context()
    memory = state.recent_briefs(today)
    published = state.read_published()

    def research_beat(item):
        key, beat = item
        try:
            return key, pipe.run(
                state.prompt("beat_research", date=day, beat=beat),
                strategy=strategy, web=True, label=f"research:{key}",
            )
        except Exception as exc:
            logger.error("beat %s failed, continuing without it: %s", key, exc)
            return key, None

    def research_radar():
        targets = "\n".join(f"- {t}" for t in cfg["reply_targets"])
        try:
            return pipe.run(
                state.prompt("reply_radar", date=day, targets=targets),
                strategy=strategy, web=True, label="research:reply-radar",
            )
        except Exception as exc:
            logger.error("reply radar failed, continuing without it: %s", exc)
            return None

    logger.info("=== 1/6 live research across %d beats + reply radar ===", len(beats))
    with ThreadPoolExecutor(max_workers=3) as pool:
        beat_futures = [pool.submit(research_beat, item) for item in beats.items()]
        radar_future = pool.submit(research_radar)
        research = {key: text for key, text in (f.result() for f in beat_futures) if text}
        radar = radar_future.result()
    required = min(MIN_BEATS_FOR_BRIEF, len(beats))
    if len(research) < required:
        raise click.ClickException(
            f"only {len(research)}/{len(beats)} research beats succeeded — "
            "refusing to write a brief from thin research; see logs"
        )
    research_notes = "\n\n".join(f"## Beat: {k}\n{v}" for k, v in research.items())

    logger.info("=== 2/6 digest: what deserves attention today ===")
    digest = pipe.run(
        state.prompt("digest", date=day, research=research_notes),
        strategy=strategy, label="digest", max_tokens=12000,
    )

    logger.info("=== 3/6 angles: original takes worth sharing ===")
    angles = pipe.run(
        state.prompt("angles", date=day, research=research_notes,
                     memory=memory, published=published),
        strategy=strategy, label="angles",
    )

    logger.info("=== 4/6 drafts + red team ===")
    drafts = pipe.run(
        state.prompt("drafts", date=day, angles=angles),
        strategy=strategy, label="drafts", max_tokens=32000,
    )
    finals = pipe.run(
        state.prompt("redteam", date=day, drafts=drafts, angles=angles),
        strategy=strategy, label="redteam", max_tokens=32000,
    )

    if radar:
        logger.info("=== 5/6 replies to big accounts ===")
        replies = pipe.run(
            state.prompt("replies", date=day, radar=radar),
            strategy=strategy, label="replies",
        )
    else:
        replies = ("## Conversations worth joining\n\n"
                   "*(reply radar failed this run — check the logs; "
                   "it will run again tomorrow)*")

    logger.info("=== 6/6 editor's memo ===")
    memo = pipe.run(
        state.prompt("memo", date=day, digest=digest, finals=finals,
                     replies=replies, memory=memory),
        strategy=strategy, label="memo", max_tokens=8000,
    )

    body = "\n\n---\n\n".join([
        f"# Daily Growth Brief — {day}",
        digest,
        finals,
        replies,
        memo,
    ])
    body = add_intent_links(body)
    path = state.brief_path(day)
    path.write_text(body + "\n", encoding="utf-8")
    click.echo(f"\nBrief ready: {path}")
    click.echo("Review, adjust, publish. Then log what you shipped:")
    click.echo('  python3 -m growth.daily log-published "the tweet text"')


@cli.command()
def weekly():
    """Weekly strategy review: week in review, scoreboard, drift check,
    pending calls, next week's priorities, and system self-improvements."""
    pipe, cfg = _pipeline()
    _require_api_key(cfg)
    today = _today(cfg)
    year, week, _ = today.isocalendar()
    week_id = f"{year}-W{week:02d}"
    result = pipe.run(
        state.prompt(
            "weekly", date=str(today), week=week_id,
            briefs=state.recent_briefs(today, days=7),
            published=state.read_published(20000),
            analytics=state.read_analytics() or "(no analytics exports available)",
        ),
        strategy=state.strategy_context(), label="weekly", max_tokens=24000,
    )
    written = state.apply_file_blocks(result)
    report = state.FILE_BLOCK_RE.sub("", result).strip()
    path = state.brief_path(f"{week_id}-weekly")
    path.write_text(report + "\n", encoding="utf-8")
    click.echo(f"Weekly review written: {path}")
    for f in written:
        click.echo(f"Updated: growth/{f}")


@cli.command()
def retro():
    """Learn from performance data and evolve the playbook."""
    pipe, cfg = _pipeline()
    _require_api_key(cfg)
    day = str(_today(cfg))
    analytics = state.read_analytics()
    if not analytics:
        click.echo(
            f"No analytics found. Export your X analytics CSV "
            f"(x.com/i/account_analytics → download) into {ANALYTICS_DIR}/"
        )
        sys.exit(1)
    result = pipe.run(
        state.prompt("retro", date=day, analytics=analytics,
                     published=state.read_published(20000)),
        strategy=state.strategy_context(), label="retro", max_tokens=32000,
    )
    written = state.apply_file_blocks(result)
    report = state.FILE_BLOCK_RE.sub("", result).strip()
    path = state.brief_path(f"{day}-retro")
    path.write_text(report + "\n", encoding="utf-8")
    click.echo(f"Retro written: {path}")
    for f in written:
        click.echo(f"Updated: growth/{f}")


@cli.command()
def voice():
    """Calibrate voice.md from your own tweet archive."""
    pipe, cfg = _pipeline()
    _require_api_key(cfg)
    archive = state.read_tweet_archive()
    if not archive:
        click.echo(
            f"No tweet archive found. Put your X archive's tweets.js (or any "
            f".txt/.csv dump of your tweets) into {TWEETS_DIR}/"
        )
        sys.exit(1)
    result = pipe.run(
        state.prompt("voice_ingest", archive=archive,
                     current=state.strategy("voice")),
        label="voice", max_tokens=16000,
    )
    written = state.apply_file_blocks(result)
    click.echo(f"Updated: {', '.join(written) if written else 'nothing (no file block returned)'}")


@cli.command()
def site():
    """Build the interactive brief site (site/index.html)."""
    from growth.site import build

    path = build()
    click.echo(f"Site built: {path} — open it in a browser, or let the "
               "publish-site workflow deploy it to GitHub Pages.")


@cli.command("log-published")
@click.argument("text", required=True)
@click.option("--date", "day", default=None, help="Publish date, default today.")
def log_published(text, day):
    """Record something you actually published on X."""
    day = day or str(_today(load_growth_config()))
    state.append_published(day, text)
    click.echo(f"Logged under {day} in growth/published/log.md")


@cli.command()
def doctor():
    """Check the engine is ready to run."""
    cfg = load_growth_config()
    key = cfg.get("api_key") or os.environ.get("ANTHROPIC_API_KEY")
    click.echo(f"{'model:':<18}{cfg['model']}")
    click.echo(f"{'timezone:':<18}{cfg.get('timezone')} (today there: {_today(cfg)})")
    click.echo(f"{'api key:':<18}{'✓ configured' if key else '✗ missing (config.yaml ai.api_key or ANTHROPIC_API_KEY)'}")
    for name in ("voice", "positioning", "playbook", "experiments"):
        ok = bool(state.strategy(name))
        click.echo(f"{'strategy/' + name + '.md:':<18}{'✓' if ok else '✗ missing'}")
    click.echo(f"{'analytics:':<18}{'✓ found' if state.read_analytics() else f'none yet ({ANALYTICS_DIR}/)'}")
    click.echo(f"{'tweet archive:':<18}{'✓ found' if state.read_tweet_archive() else f'none yet ({TWEETS_DIR}/)'}")


if __name__ == "__main__":
    cli()
