import json
import time

import feedparser

import bot
import sitegen

CFG = {"name": "AI Pulse Daily", "site_url": "https://example.github.io/x", "tg_link": "https://t.me/live",
       "colors": bot.CAT_COLORS, "emojis": bot.CATEGORIES}


def post(i, **kw):
    d = dict(id=f"id{i}", ts=int(time.time()) - i * 100, date="2026-12-19", time="10:00", headline=f"Headline {i}",
             summary="Summary <script>alert(1)</script>", key_detail="Detail", category="Models", kind="news",
             source="OpenAI", url=f"https://openai.com/{i}", badge="🏢 Company announcement", also=None, tg="")
    d.update(kw)
    return d


def test_build_writes_all_files_and_escapes_html(tmp_path):
    posts = [post(1), post(2, url="javascript:alert(1)"), post(3, removed=True, reason="Wrong", summary="")]
    files = sitegen.build(tmp_path, posts, CFG)
    for f in ("index.html", "corrections.html", "feed.xml", "posts.json", "sitemap.xml", "robots.txt",
              "archive/2026-12.html", ".nojekyll"):
        assert f in files and (tmp_path / f).exists()
    index = (tmp_path / "index.html").read_text()
    assert "<script>alert(1)</script>" not in index.split("<script>")[0]       # content is escaped
    assert "javascript:alert" not in index                                      # unsafe links neutralised
    assert "Headline 1" in index and "Headline 3" not in index                  # removed posts hidden
    assert "Headline 3" in (tmp_path / "corrections.html").read_text()
    for f in ("index.html", "corrections.html", "archive/2026-12.html"):       # links to our other sites everywhere
        assert sitegen.MORE_FROM_US in (tmp_path / f).read_text()
    assert "Join on Telegram" in index and 'href="feed.xml"' in index


def test_rss_is_valid_and_limited(tmp_path):
    sitegen.build(tmp_path, [post(i) for i in range(60)], CFG)
    feed = feedparser.parse((tmp_path / "feed.xml").read_bytes())
    assert not feed.bozo and len(feed.entries) == 50
    assert feed.entries[0].link.startswith("https://openai.com/")


def test_no_site_url_means_no_sitemap(tmp_path):
    files = sitegen.build(tmp_path, [post(1)], dict(CFG, site_url=""))
    assert "sitemap.xml" not in files and "robots.txt" not in files


def test_empty_archive_builds(tmp_path):
    sitegen.build(tmp_path, [], CFG)
    assert "No posts yet" in (tmp_path / "index.html").read_text()
    assert json.loads((tmp_path / "posts.json").read_text()) == []
