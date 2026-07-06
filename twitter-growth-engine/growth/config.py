"""Configuration for the growth engine.

Reads the repo's config.yaml when present (reuses ai.api_key), otherwise
falls back to the ANTHROPIC_API_KEY environment variable so the GitHub
Action can run without a config file.
"""

from pathlib import Path

import yaml

GROWTH_DIR = Path(__file__).parent
REPO_DIR = GROWTH_DIR.parent

STRATEGY_DIR = GROWTH_DIR / "strategy"
PROMPTS_DIR = GROWTH_DIR / "prompts"
BRIEFS_DIR = GROWTH_DIR / "briefs"
PUBLISHED_DIR = GROWTH_DIR / "published"
DATA_DIR = GROWTH_DIR / "data"          # gitignored: personal exports live here
ANALYTICS_DIR = DATA_DIR / "analytics"  # X analytics CSV exports
TWEETS_DIR = DATA_DIR / "tweets"        # your tweet archive, for voice calibration

DEFAULT_MODEL = "claude-opus-4-8"

DEFAULTS = {
    "model": DEFAULT_MODEL,
    "timezone": "Asia/Shanghai",
    "reply_targets": [
        "Elon Musk (@elonmusk)",
        "Sam Altman (@sama)",
        "Andrej Karpathy (@karpathy)",
        "Paul Graham (@paulg)",
        "Naval Ravikant (@naval)",
        "Dario Amodei (@DarioAmodei)",
        "Demis Hassabis (@demishassabis)",
        "Jensen Huang (NVIDIA)",
        "Satya Nadella (@satyanadella)",
        "Marc Andreessen (@pmarca)",
        "Garry Tan (@garrytan)",
        "Yann LeCun (@ylecun)",
        "Elad Gil (@eladgil)",
        "Aaron Levie (@levie)",
    ],
}


def load_growth_config() -> dict:
    cfg = dict(DEFAULTS)
    config_path = REPO_DIR / "config.yaml"
    if config_path.exists():
        with open(config_path) as f:
            raw = yaml.safe_load(f) or {}
        cfg["api_key"] = (raw.get("ai") or {}).get("api_key")
        cfg.update(raw.get("growth") or {})
    return cfg
