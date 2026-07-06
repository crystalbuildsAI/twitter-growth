"""Tests for the growth engine (no network — the API client is faked)."""

from types import SimpleNamespace

import pytest
from click.testing import CliRunner

from growth import state
from growth.links import add_intent_links, intent_url
from growth.pipeline import Pipeline


def test_prompt_substitution():
    text = state.prompt("digest", date="2026-07-02", research="RESEARCH_MARKER")
    assert "2026-07-02" in text
    assert "RESEARCH_MARKER" in text
    assert "$research" not in text


def test_prompt_leaves_unknown_dollars_alone():
    text = state.prompt("beat_research", date="2026-07-02", beat="test beat")
    assert "test beat" in text


def test_apply_file_blocks_writes_strategy(tmp_path, monkeypatch):
    monkeypatch.setattr(state, "STRATEGY_DIR", tmp_path)
    written = state.apply_file_blocks(
        "report text\n"
        "<<<FILE: strategy/playbook.md>>>\nnew playbook\n<<<END FILE>>>\n"
    )
    assert written == ["strategy/playbook.md"]
    assert (tmp_path / "playbook.md").read_text() == "new playbook\n"


def test_apply_file_blocks_rejects_traversal(tmp_path, monkeypatch):
    monkeypatch.setattr(state, "STRATEGY_DIR", tmp_path)
    written = state.apply_file_blocks(
        "<<<FILE: ../evil.md>>>\nx\n<<<END FILE>>>\n"
        "<<<FILE: strategy/run.py>>>\nx\n<<<END FILE>>>\n"
    )
    assert written == []
    assert list(tmp_path.iterdir()) == []


def test_published_log_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(state, "PUBLISHED_DIR", tmp_path)
    state.append_published("2026-07-02", "first post")
    state.append_published("2026-07-03", "second post")
    log = state.read_published()
    assert "## 2026-07-02" in log and "first post" in log
    assert log.index("first post") < log.index("second post")


def test_intent_links_only_in_ready_section():
    brief = "\n".join([
        "## Ready to publish",
        "### 1. Take — score 8/10",
        "> Line one of the tweet",
        "> line two wrapped.",
        "",
        "**Red-team notes:** fine.",
        "",
        "## Conversations worth joining",
        "> A reply that must NOT get a link",
    ])
    result = add_intent_links(brief)
    assert result.count("x.com/intent/post") == 1
    assert "Line%20one%20of%20the%20tweet%20line%20two%20wrapped." in result
    link_pos = result.index("intent/post")
    assert link_pos > result.index("line two wrapped.")
    assert link_pos < result.index("Conversations worth joining")


def test_intent_links_thread_gets_one_link_per_tweet():
    brief = "\n".join([
        "## Ready to publish",
        "> tweet one",
        "",
        "> tweet two",
        "",
        "## Killed",
        "> not a draft",
    ])
    result = add_intent_links(brief)
    assert result.count("x.com/intent/post") == 2


def test_intent_url_encoding():
    url = intent_url('50% of "AI" — really?')
    assert url.startswith("https://x.com/intent/post?text=")
    assert "%20" in url and '"' not in url and "%25" in url


def test_intent_links_idempotent():
    brief = "\n".join([
        "## Ready to publish",
        "> a tweet",
        "",
        "notes after",
    ])
    once = add_intent_links(brief)
    twice = add_intent_links(once)
    assert once == twice
    assert twice.count("x.com/intent/post") == 1


def test_site_builder(tmp_path):
    from growth import site

    out = site.build(tmp_path / "index.html")
    html = out.read_text(encoding="utf-8")
    assert html.startswith("<!doctype html>")
    assert html.count('<article class="brief"') >= 2
    assert 'value="b-2026-07-02"' in html and 'value="b-2026-07-04"' in html
    assert "x.com/intent/post" in html
    assert ":root[data-theme=\"dark\"]" in html

    fragment = site.build(tmp_path / "fragment.html", wrap=False).read_text(encoding="utf-8")
    assert not fragment.startswith("<!doctype")
    assert fragment.startswith("<title>")


class FakeStream:
    def __init__(self, message):
        self.message = message

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get_final_message(self):
        return self.message


def fake_message(stop_reason, text="hello"):
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=[SimpleNamespace(type="text", text=text)],
        usage=SimpleNamespace(output_tokens=7),
    )


def make_pipeline(responses):
    pipe = Pipeline(api_key="test-key")
    calls = []

    def stream(**kwargs):
        calls.append(kwargs)
        return FakeStream(responses.pop(0))

    pipe.client = SimpleNamespace(messages=SimpleNamespace(stream=stream))
    return pipe, calls


def test_pipeline_returns_text_and_passes_tools():
    pipe, calls = make_pipeline([fake_message("end_turn", "the answer")])
    result = pipe.run("prompt", strategy="STRAT", web=True, label="t")
    assert result == "the answer"
    assert calls[0]["tools"][0]["name"] == "web_search"
    assert "STRAT" in calls[0]["system"]
    assert calls[0]["thinking"] == {"type": "adaptive"}


def test_pipeline_continues_on_pause_turn():
    pipe, calls = make_pipeline([
        fake_message("pause_turn", "partial"),
        fake_message("end_turn", "complete"),
    ])
    assert pipe.run("prompt", web=True) == "complete"
    assert len(calls) == 2
    followup = calls[1]["messages"]
    assert followup[0]["role"] == "user"
    assert followup[1]["role"] == "assistant"


def test_pipeline_raises_on_refusal():
    pipe, _ = make_pipeline([fake_message("refusal", "")])
    with pytest.raises(RuntimeError):
        pipe.run("prompt")


def test_cli_doctor_runs():
    from growth.daily import cli

    result = CliRunner().invoke(cli, ["doctor"])
    assert result.exit_code == 0
    assert "model:" in result.output
    assert "strategy/voice.md" in result.output


def test_cli_log_published(tmp_path, monkeypatch):
    from growth.daily import cli

    monkeypatch.setattr(state, "PUBLISHED_DIR", tmp_path)
    result = CliRunner().invoke(
        cli, ["log-published", "shipped it", "--date", "2026-07-02"]
    )
    assert result.exit_code == 0
    assert "shipped it" in (tmp_path / "log.md").read_text()


class FakePipeline:
    """Stands in for Pipeline in end-to-end CLI tests: canned text per stage."""

    fail_labels: set = set()

    def __init__(self, *args, **kwargs):
        pass

    def run(self, prompt, **kwargs):
        label = kwargs.get("label", "")
        if label in self.fail_labels:
            raise RuntimeError(f"simulated failure in {label}")
        if label == "redteam":
            return "## Ready to publish\n\n### 1. Take — 8/10\n\n> the draft tweet\n"
        if label == "replies":
            return "## Conversations worth joining\n\n> a reply, no link\n"
        return f"## Section for {label}\n\ncontent from {label}"


def test_cli_brief_end_to_end(tmp_path, monkeypatch):
    import growth.daily as daily

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(daily, "Pipeline", FakePipeline)
    monkeypatch.setattr(state, "BRIEFS_DIR", tmp_path / "briefs")
    monkeypatch.setattr(state, "PUBLISHED_DIR", tmp_path / "published")
    FakePipeline.fail_labels = {"research:weak-signals"}  # one beat fails

    result = CliRunner().invoke(daily.cli, ["brief", "--date", "2026-07-05"])
    assert result.exit_code == 0, result.output

    brief = (tmp_path / "briefs" / "2026-07-05.md").read_text()
    assert brief.startswith("# Daily Growth Brief — 2026-07-05")
    assert "Ready to publish" in brief and "Conversations worth joining" in brief
    assert brief.count("x.com/intent/post") == 1  # draft linked, reply not
    assert "the%20draft%20tweet" in brief


def test_cli_brief_requires_api_key(tmp_path, monkeypatch):
    import growth.daily as daily

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    base = {**daily.load_growth_config(), "api_key": None}
    monkeypatch.setattr(daily, "load_growth_config", lambda: base)
    monkeypatch.setattr(state, "BRIEFS_DIR", tmp_path / "briefs")

    result = CliRunner().invoke(daily.cli, ["brief", "--date", "2026-07-05"])
    assert result.exit_code != 0
    assert "no Anthropic API key" in result.output
    assert "/growth" in result.output  # points to the no-key path
    assert not (tmp_path / "briefs" / "2026-07-05.md").exists()


def test_cli_brief_aborts_when_research_too_thin(tmp_path, monkeypatch):
    import growth.daily as daily

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(daily, "Pipeline", FakePipeline)
    monkeypatch.setattr(state, "BRIEFS_DIR", tmp_path / "briefs")
    monkeypatch.setattr(state, "PUBLISHED_DIR", tmp_path / "published")
    FakePipeline.fail_labels = {f"research:{k}" for k in daily.BEATS}

    result = CliRunner().invoke(daily.cli, ["brief", "--date", "2026-07-05"])
    assert result.exit_code != 0
    assert "refusing to write a brief" in result.output
    assert not (tmp_path / "briefs" / "2026-07-05.md").exists()
