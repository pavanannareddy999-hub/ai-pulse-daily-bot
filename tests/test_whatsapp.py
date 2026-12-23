import html

import bot
import whatsapp
from conftest import PICK, cand, fake_now

POST = {"headline": "Acme *ships* Orion & co", "summary": "A < B.", "key_detail": "81.5%", "category": "Models",
        "kind": "news", "source": "OpenAI", "url": "https://openai.com/a_b?x=1&y=2", "also": None, "badge": ""}


def test_text_format():
    t = whatsapp.build_text(bot, POST)
    assert "*Acme ships Orion & co*" in t and POST["url"] in t and "<" not in t.replace("A < B", "")
    assert "https://t.me/live" in t


def test_limits(monkeypatch):
    assert whatsapp.wanted({}, "news", 600)
    assert not whatsapp.wanted({"whatsapp": [0]}, "news", 700)
    assert whatsapp.wanted({"whatsapp": [0]}, "news", 800)
    assert whatsapp.wanted({"whatsapp": [0]}, "breaking", 700)
    assert not whatsapp.wanted({"whatsapp": [0, -1, 1]}, "breaking", 1200)
    assert not whatsapp.wanted({}, "paper", 600)
    monkeypatch.setenv("WHATSAPP_PER_DAY", "0")
    assert not whatsapp.wanted({}, "breaking", 600)


def test_live_post_sends_one_copy_per_daypart(tgm, pipeline, state, monkeypatch):
    fake_now(monkeypatch, 2026, 12, 19, 10, 0)
    st, ds = state
    pipeline([cand()])
    assert bot.post_one(st, ds, False, False)
    (dm,) = tgm.dms
    assert dm["caption"].startswith("<pre>") and f"*{PICK['headline']}*" in html.unescape(dm["caption"])
    assert ds["whatsapp"] == [0] and ds["posts"][-1]["whatsapp"]
    bot.retract(st, "last", False)
    assert "WhatsApp" in tgm.alerts[-1]


def test_staging_sends_no_copy(tgm, pipeline, state, monkeypatch):
    monkeypatch.setenv("POST_TARGET", "staging")
    st, ds = state
    pipeline([cand()])
    assert bot.post_one(st, ds, False, False)
    assert not tgm.dms and "whatsapp" not in ds


def test_failure_never_breaks_post(tgm, pipeline, state, monkeypatch):
    monkeypatch.setattr(whatsapp, "send", lambda *a: 1 / 0)
    st, ds = state
    pipeline([cand()])
    assert bot.post_one(st, ds, False, False) and len(ds["posts"]) == 1 and "whatsapp" not in ds


def test_long_text_is_sent_separately(tgm, monkeypatch):
    sent = []
    real = bot.requests.post
    monkeypatch.setattr(bot.requests, "post", lambda u, **k: sent.append((u, k)) or real(u, **k))
    assert whatsapp.send(bot, {**POST, "summary": "x" * 1500}, b"img")
    assert sent[0][0].endswith("sendPhoto") and "caption" not in sent[0][1]["data"]
    assert sent[1][0].endswith("sendMessage") and "x" * 1500 in sent[1][1]["json"]["text"]


def test_test_mode_empty_archive(tgm):
    whatsapp.resend_latest(bot, False)
    assert not tgm.dms


def test_follow_link_in_posts():
    assert bot.WHATSAPP_URL in bot.build_post(PICK, cand(), "", None)


def test_announce_posts_once_and_pins(tgm):
    whatsapp.announce(bot, False)
    assert tgm.methods() == ["sendMessage", "pinChatMessage"]
    assert tgm.calls[0][1]["chat_id"] == "@live" and bot.WHATSAPP_URL in tgm.calls[0][1]["text"]
