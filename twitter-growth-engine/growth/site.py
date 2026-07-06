"""Static site generator: growth/briefs/*.md → one interactive HTML page.

Build locally:  python3 -m growth.site        (writes site/index.html)
The publish-site workflow runs this and deploys to GitHub Pages whenever a
new brief lands, so the page updates itself every morning.

Standalone on purpose: needs only the `markdown` package, so the Pages
workflow doesn't have to install the whole engine's dependencies.
"""

from __future__ import annotations

import argparse
import os
import re
from email.utils import format_datetime
from datetime import datetime, timezone, timedelta
from pathlib import Path

import markdown

GROWTH_DIR = Path(__file__).parent
BRIEFS_DIR = GROWTH_DIR / "briefs"
DEFAULT_OUT = GROWTH_DIR.parent / "site" / "index.html"

DAILY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
WEEKLY_RE = re.compile(r"^\d{4}-W\d{2}-weekly$")
RETRO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-retro$")

STYLE = """
:root {
  --paper: #F5F7F4;
  --ink: #1A211D;
  --muted: #5D6A62;
  --line: #D9E0D8;
  --wash: #ECF0EA;
  --signal: #0B7A4B;
  --signal-ink: #F5F7F4;
  --posted: #8A958D;
  color-scheme: light dark;
}
@media (prefers-color-scheme: dark) {
  :root {
    --paper: #111613;
    --ink: #E6ECE7;
    --muted: #93A098;
    --line: #2A332D;
    --wash: #1A211C;
    --signal: #4AD695;
    --signal-ink: #0C120E;
    --posted: #5C665F;
  }
}
:root[data-theme="light"] {
  --paper: #F5F7F4; --ink: #1A211D; --muted: #5D6A62; --line: #D9E0D8;
  --wash: #ECF0EA; --signal: #0B7A4B; --signal-ink: #F5F7F4; --posted: #8A958D;
}
:root[data-theme="dark"] {
  --paper: #111613; --ink: #E6ECE7; --muted: #93A098; --line: #2A332D;
  --wash: #1A211C; --signal: #4AD695; --signal-ink: #0C120E; --posted: #5C665F;
}
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; }
body {
  margin: 0;
  background: var(--paper);
  color: var(--ink);
  font-family: "Iowan Old Style", "Palatino Linotype", Palatino, Georgia, serif;
  font-size: 17px;
  line-height: 1.65;
}
.topbar {
  position: sticky; top: 0; z-index: 10;
  display: flex; align-items: center; gap: 12px;
  padding: 10px 16px;
  background: var(--paper);
  border-bottom: 1px solid var(--line);
  font-family: -apple-system, "SF Pro Text", "Segoe UI", system-ui, sans-serif;
}
.brand { font-weight: 700; font-size: 14px; letter-spacing: .08em; text-transform: uppercase; }
.brand b { color: var(--signal); }
.topbar select {
  margin-left: auto; max-width: 46vw;
  font: inherit; font-size: 14px;
  color: var(--ink); background: var(--wash);
  border: 1px solid var(--line); border-radius: 6px; padding: 6px 8px;
}
#theme {
  font: inherit; font-size: 14px; line-height: 1;
  background: none; border: 1px solid var(--line); border-radius: 6px;
  color: var(--muted); padding: 7px 9px; cursor: pointer;
}
.chips {
  display: flex; gap: 8px; overflow-x: auto;
  padding: 10px 16px; max-width: 760px; margin: 0 auto;
  font-family: -apple-system, "SF Pro Text", "Segoe UI", system-ui, sans-serif;
  scrollbar-width: none;
}
.chips::-webkit-scrollbar { display: none; }
.chips a {
  flex: none; font-size: 12.5px; letter-spacing: .02em;
  color: var(--muted); text-decoration: none;
  border: 1px solid var(--line); border-radius: 999px; padding: 4px 12px;
}
.chips a:hover, .chips a:focus-visible { color: var(--signal); border-color: var(--signal); }
main { max-width: 760px; margin: 0 auto; padding: 8px 20px 96px; }
article.brief h1 {
  font-size: 27px; line-height: 1.25; text-wrap: balance;
  margin: 24px 0 8px; letter-spacing: -0.01em;
}
article.brief h2 {
  font-family: -apple-system, "SF Pro Text", "Segoe UI", system-ui, sans-serif;
  font-size: 13px; font-weight: 700;
  letter-spacing: .14em; text-transform: uppercase;
  color: var(--signal);
  border-top: 1px solid var(--line);
  padding-top: 22px; margin: 40px 0 14px;
}
article.brief h3 { font-size: 19px; margin: 26px 0 8px; text-wrap: balance; }
article.brief a { color: var(--signal); text-decoration-thickness: 1px; text-underline-offset: 2px; }
article.brief hr { border: 0; border-top: 1px solid var(--line); margin: 36px 0; }
article.brief li { margin: 6px 0; }
article.brief blockquote {
  margin: 18px 0 6px;
  padding: 14px 16px;
  background: var(--wash);
  border: 1px solid var(--line);
  border-left: 3px solid var(--signal);
  border-radius: 0 8px 8px 0;
  font-family: ui-monospace, "SF Mono", SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 14.5px; line-height: 1.6;
}
article.brief blockquote p { margin: 0; }
article.brief blockquote p + p { margin-top: 10px; }
blockquote.is-posted { opacity: .55; border-left-color: var(--posted); }
blockquote.is-posted::after {
  content: "已发布 ✓";
  display: block; margin-top: 8px;
  font-family: -apple-system, system-ui, sans-serif;
  font-size: 12px; color: var(--posted); letter-spacing: .06em;
}
.actions {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  margin: 0 0 22px;
  font-family: -apple-system, "SF Pro Text", "Segoe UI", system-ui, sans-serif;
}
.actions a.post, .actions button {
  font-size: 13px; font-weight: 600; line-height: 1;
  border-radius: 7px; padding: 8px 14px; cursor: pointer;
  text-decoration: none;
}
.actions a.post { background: var(--signal); color: var(--signal-ink); border: 1px solid var(--signal); }
.actions button { background: none; color: var(--ink); border: 1px solid var(--line); }
.actions button:hover, .actions a.post:hover { filter: brightness(1.08); }
.actions .flash { color: var(--signal); font-size: 12.5px; }
footer {
  max-width: 760px; margin: 0 auto; padding: 0 20px 48px;
  font-family: -apple-system, system-ui, sans-serif;
  font-size: 12.5px; color: var(--muted);
}
@media (prefers-reduced-motion: no-preference) {
  article.brief { animation: rise .25s ease; }
  @keyframes rise { from { opacity: 0; transform: translateY(4px); } }
}
"""

SCRIPT = """
(function () {
  var store = (function () {
    try {
      localStorage.setItem("growth:probe", "1");
      localStorage.removeItem("growth:probe");
      return localStorage;
    } catch (e) {
      var mem = {};
      return {
        getItem: function (k) { return mem[k] || null; },
        setItem: function (k, v) { mem[k] = String(v); },
      };
    }
  })();

  function copyText(text, onDone) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(onDone, function () { fallback(); });
    } else { fallback(); }
    function fallback() {
      var area = document.createElement("textarea");
      area.value = text;
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      try { document.execCommand("copy"); onDone(); } catch (e) {}
      area.remove();
    }
  }

  var root = document.documentElement;
  var saved = store.getItem("growth:theme");
  if (saved) root.dataset.theme = saved;
  document.getElementById("theme").addEventListener("click", function () {
    var dark = root.dataset.theme
      ? root.dataset.theme === "dark"
      : matchMedia("(prefers-color-scheme: dark)").matches;
    root.dataset.theme = dark ? "light" : "dark";
    store.setItem("growth:theme", root.dataset.theme);
  });

  var select = document.getElementById("picker");
  var articles = Array.prototype.slice.call(document.querySelectorAll("article.brief"));
  var chips = document.getElementById("chips");

  function show(id) {
    var found = false;
    articles.forEach(function (a) {
      var active = a.id === id;
      a.hidden = !active;
      if (active) found = true;
    });
    if (!found && articles.length) { articles[0].hidden = false; id = articles[0].id; }
    select.value = id;
    chips.innerHTML = "";
    var current = document.getElementById(id);
    current.querySelectorAll("h2").forEach(function (h, i) {
      h.id = id + "-s" + i;
      var link = document.createElement("a");
      link.href = "#" + h.id;
      link.textContent = h.textContent.replace(/^[#\\s]+/, "");
      chips.appendChild(link);
    });
    if (location.hash.slice(1) !== id) history.replaceState(null, "", "#" + id);
    window.scrollTo(0, 0);
  }

  select.addEventListener("change", function () { show(select.value); });
  window.addEventListener("hashchange", function () {
    var id = location.hash.slice(1);
    if (document.getElementById(id) && id.indexOf("-s") === -1) show(id);
  });

  articles.forEach(function (article) {
    var n = 0;
    article.querySelectorAll('a[href^="https://x.com/intent/post"]').forEach(function (a) {
      var idx = n++;
      var key = "growth:posted:" + article.id + ":" + idx;
      var p = a.closest("p");
      var bq = a.closest("blockquote");
      var quote = bq;
      if (!quote && p && p.previousElementSibling &&
          p.previousElementSibling.tagName === "BLOCKQUOTE") {
        quote = p.previousElementSibling;
      }
      var ref = bq || p || a;
      var row = document.createElement("div");
      row.className = "actions";
      ref.parentNode.insertBefore(row, ref.nextSibling);
      if (p) p.remove();
      a.className = "post";
      a.target = "_blank";
      a.rel = "noopener";
      a.textContent = "发布 →";
      var copy = document.createElement("button");
      copy.type = "button";
      copy.textContent = "复制";
      copy.addEventListener("click", function () {
        var text = decodeURIComponent(new URL(a.href).searchParams.get("text") || "");
        copyText(text, function () { flash(row, "已复制"); });
      });
      var done = document.createElement("button");
      done.type = "button";
      function paint() {
        var posted = store.getItem(key) === "1";
        done.textContent = posted ? "撤销标记" : "标记已发";
        if (quote) quote.classList.toggle("is-posted", posted);
      }
      done.addEventListener("click", function () {
        var posted = store.getItem(key) === "1";
        store.setItem(key, posted ? "0" : "1");
        paint();
      });
      paint();
      row.appendChild(a);
      row.appendChild(copy);
      row.appendChild(done);
    });
  });

  function flash(row, message) {
    var note = row.querySelector(".flash") || row.appendChild(document.createElement("span"));
    note.className = "flash";
    note.textContent = message;
    setTimeout(function () { note.textContent = ""; }, 1600);
  }

  var initial = location.hash.slice(1);
  show(document.getElementById(initial) ? initial : (articles[0] && articles[0].id));
})();
"""

SHELL = """<title>Growth Briefs · 每日增长简报</title>
<style>__STYLE__</style>
<header class="topbar">
  <span class="brand">Growth <b>Briefs</b></span>
  <select id="picker" aria-label="选择日期">__OPTIONS__</select>
  <button id="theme" type="button" aria-label="切换深浅色">◐</button>
</header>
<nav class="chips" id="chips" aria-label="本篇章节"></nav>
<main>__ARTICLES__</main>
<footer>由自主增长引擎每日生成 · 「发布 →」直接打开 X 发帖框 · 「标记已发」只保存在你自己的浏览器里</footer>
<script>__SCRIPT__</script>
"""


def collect_briefs() -> dict[str, list[Path]]:
    groups: dict[str, list[Path]] = {"日报": [], "周报": [], "复盘": []}
    for path in BRIEFS_DIR.glob("*.md"):
        if DAILY_RE.match(path.stem):
            groups["日报"].append(path)
        elif WEEKLY_RE.match(path.stem):
            groups["周报"].append(path)
        elif RETRO_RE.match(path.stem):
            groups["复盘"].append(path)
    for paths in groups.values():
        paths.sort(key=lambda p: p.stem, reverse=True)
    return groups


def render_fragment() -> str:
    groups = collect_briefs()
    options, articles = [], []
    for label, paths in groups.items():
        if not paths:
            continue
        options.append(f'<optgroup label="{label}">')
        for path in paths:
            body = markdown.markdown(
                path.read_text(encoding="utf-8"), extensions=["extra"]
            )
            article_id = f"b-{path.stem}"
            options.append(f'<option value="{article_id}">{path.stem}</option>')
            articles.append(f'<article class="brief" id="{article_id}" hidden>{body}</article>')
        options.append("</optgroup>")
    if not articles:
        articles.append("<article class='brief'><h1>还没有 brief</h1><p>运行 "
                        "<code>python3 -m growth.daily brief</code> 生成第一份。</p></article>")
    return (
        SHELL
        .replace("__STYLE__", STYLE)
        .replace("__SCRIPT__", SCRIPT)
        .replace("__OPTIONS__", "".join(options))
        .replace("__ARTICLES__", "\n".join(articles))
    )


def render_feed(base_url: str) -> str:
    """RSS feed so friends can subscribe; one item per daily brief."""
    base = base_url.rstrip("/")
    items = []
    for path in collect_briefs()["日报"]:
        day = path.stem
        pub = datetime.fromisoformat(day).replace(
            hour=6, tzinfo=timezone(timedelta(hours=8))
        )
        summary = re.sub(r"[#>*\[\]()`_-]", " ", path.read_text(encoding="utf-8"))
        summary = " ".join(summary.split())[:280]
        items.append(
            f"<item><title>Growth Brief {day}</title>"
            f"<link>{base}/#b-{day}</link>"
            f"<guid isPermaLink=\"false\">growth-brief-{day}</guid>"
            f"<pubDate>{format_datetime(pub)}</pubDate>"
            f"<description>{summary}</description></item>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0"><channel>'
        "<title>Growth Briefs · 每日增长简报</title>"
        f"<link>{base}/</link>"
        "<description>Daily publish-ready briefs from the autonomous growth engine</description>"
        + "".join(items)
        + "</channel></rss>\n"
    )


def build(out: Path = DEFAULT_OUT, wrap: bool = True, base_url: str | None = None) -> Path:
    fragment = render_fragment()
    base_url = base_url if base_url is not None else os.environ.get("SITE_URL", "")
    out.parent.mkdir(parents=True, exist_ok=True)
    if wrap:
        feed_link = (
            f'<link rel="alternate" type="application/rss+xml" '
            f'title="Growth Briefs" href="{base_url.rstrip("/")}/feed.xml">\n'
            if base_url else ""
        )
        html = (
            "<!doctype html>\n<html lang=\"zh-CN\">\n<head>\n"
            "<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            "<meta name=\"description\" content=\"每日增长简报:红队后的成稿、一键发布\">\n"
            "<meta property=\"og:title\" content=\"Growth Briefs · 每日增长简报\">\n"
            "<meta property=\"og:description\" content=\"每天自动生成:今日要闻、待发布成稿、值得加入的对话\">\n"
            "<meta property=\"og:type\" content=\"website\">\n"
            "<meta name=\"theme-color\" media=\"(prefers-color-scheme: light)\" content=\"#F5F7F4\">\n"
            "<meta name=\"theme-color\" media=\"(prefers-color-scheme: dark)\" content=\"#111613\">\n"
            + feed_link +
            "</head>\n<body>\n" + fragment + "\n</body>\n</html>\n"
        )
        if base_url:
            (out.parent / "feed.xml").write_text(render_feed(base_url), encoding="utf-8")
    else:
        html = fragment
    out.write_text(html, encoding="utf-8")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--fragment", action="store_true",
                        help="emit body-only fragment (for claude.ai artifacts)")
    args = parser.parse_args()
    path = build(Path(args.out), wrap=not args.fragment)
    print(f"site written: {path}")
