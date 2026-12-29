import json
import time
from datetime import datetime

import pytest

import bot
from conftest import ARTICLE, PICK, cand, fake_now


# ---------- schedule ----------
def test_plan_is_deterministic_and_within_windows():
    for d in ["2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-27"]:
        plan = bot.plan_for(d)
        assert plan == bot.plan_for(d)
        assert 6 <= len(plan) <= 7
        mins = [m for m, _ in plan]
        assert mins == sorted(mins)
        assert all(any(w[0] * 60 + w[1] <= m <= w[2] * 60 + w[3] for w in bot.WINDOWS) for m in mins)


def test_days_before_the_switch_keep_the_old_plan():
    plan = bot.plan_for("2026-12-20")
    assert 4 <= len(plan) <= 5
    assert [k for _, k in plan].count("paper") == 1
    assert [m for m, _ in plan] == [542, 720, 1036, 1218]       # unchanged from the plan the bot already ran


def test_one_special_lane_per_day_never_first_slot():
    expected = {0: "paper", 1: "tool", 2: "paper", 3: "tool", 4: "paper", 5: "tool", 6: "paper"}
    for day in ["2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25", "2026-12-26", "2026-12-27"]:
        kinds = [k for _, k in bot.plan_for(day)]
        wd = datetime.strptime(day, "%Y-%m-%d").weekday()
        assert kinds[0] == "news"
        extra = {"term"} if wd in bot.TERM_WEEKDAYS else set()
        assert kinds.count(expected[wd]) == 1 and set(kinds) - {"news"} == {expected[wd]} | extra
        assert kinds.count("term") == len(extra)


def test_quiet_hours():
    assert bot.is_quiet(21 * 60 + 5) and bot.is_quiet(6 * 60) and not bot.is_quiet(12 * 60)


# ---------- allowlist / duplicates ----------
def test_allowlist_rejects_lookalike_domains():
    assert bot.tier_of("https://openai.com/index/x") == "primary"
    assert bot.tier_of("https://www.theverge.com/a") == "press"
    assert bot.tier_of("https://evilopenai.com/x") is None
    assert bot.tier_of("https://openai.com.evil.io/x") is None
    assert bot.tier_of("https://reddit.com/r/AI") is None


def test_story_dedupe_and_corroboration():
    a = cand("OpenAI launches GPT-6 with new reasoning mode", "https://techcrunch.com/1", "TechCrunch")
    b = cand("GPT-6 from OpenAI adds reasoning mode", "https://theverge.com/2", "The Verge")
    c = cand("Nvidia earnings beat estimates", "https://wired.com/3", "Wired")
    assert bot.find_corroboration(a, [a, b, c]) is b
    assert bot.find_corroboration(c, [a, b, c]) is None
    st = bot.load_state()
    bot.remember_story(st, a["title"])
    assert bot.is_dup_story("OpenAI launches GPT-6 with a new reasoning mode", st)
    assert not bot.is_dup_story("Anthropic ships a new coding agent", st)


def test_reworded_release_is_duplicate():
    st = {"posted_titles": []}
    bot.remember_story(st, "Opus 5.6 and Sonnet 5.6 launched with improved capabilities")
    assert bot.is_dup_story("Anthropic updates Sonnet and Opus models to version 5.6", st)
    st = {"posted_titles": []}
    bot.remember_story(st, "OpenAI launches GPT-6 for developers")
    assert not bot.is_dup_story("OpenAI cuts GPT-6 API prices by half for small developers worldwide", st)   # same product, different news


def test_company_detection():
    assert bot.company_of("ChatGPT gets memory") == "OpenAI"
    assert bot.company_of("Claude adds tools") == "Anthropic"
    assert bot.company_of("Some story", "https://blog.google/x") == "Google"
    assert bot.company_of("Chip startup raises money") is None


# ---------- verification ----------
def test_verify_accepts_grounded_post():
    assert bot.verify_local(dict(PICK), ARTICLE) == []


def test_verify_rejects_invented_number_name_and_quote():
    p = dict(PICK, summary="Acme Labs said Orion-2 has a 500,000 token window and beats GPT-5 per OpenAI.")
    probs = bot.verify_local(p, ARTICLE)
    assert any("number not in article" in x for x in probs)
    assert any("name/term not in article" in x for x in probs)
    fake = dict(PICK, claims=[{"text": "x", "quote": "Orion-2 crushed every competitor in independent tests"}])
    assert any("quote not found" in x for x in bot.verify_local(fake, ARTICLE))
    assert bot.verify_local(dict(PICK, claims=[]), ARTICLE)


def test_verify_accepts_titlecase_verb_forms_but_not_invented_names():
    art = "Amazon said SageMaker now lets teams add numeric targets. The company is introducing new options."
    ok = {"headline": "Amazon SageMaker Adds Numeric Targets", "summary": "Teams can add targets.",
          "key_detail": "Amazon is Introducing options.", "claims": [{"quote": "SageMaker now lets teams add numeric targets"}]}
    assert bot.verify_local(ok, art) == []
    bad = dict(ok, summary="Teams can add targets, says Zephyrix.")
    assert any("zephyrix" in x for x in bot.verify_local(bad, art))


def test_rank_tries_primary_sources_before_press(monkeypatch):
    cs = [dict(title="a", source="Press", url="u1", score=9, snippet="", tier="press"),
          dict(title="b", source="OpenAI", url="u2", score=1, snippet="", tier="primary"),
          dict(title="c", source="Press", url="u3", score=5, snippet="", tier="press")]
    monkeypatch.setattr(bot, "gemini_json", lambda *a, **k: {"ranked": [0, 2, 1]})
    assert bot.rank_candidates(cs, "news")[0] == 1


def test_single_outlet_press_story_allowed_in_claims_mode(tgm, pipeline, state):
    st, ds = state
    pipeline([cand("Startup unveils model", "https://techcrunch.com/a", "TechCrunch")])
    assert bot.post_one(st, ds, False, False) is True
    assert "Single-outlet report" in tgm.photos[-1]["caption"]


def test_single_outlet_story_with_rumour_language_is_rejected(tgm, pipeline, state, monkeypatch):
    st, ds = state
    monkeypatch.setattr(bot, "fetch_article", lambda u: (ARTICLE + " The model was reportedly leaked.", "", "t"))
    pipeline([cand("Startup unveils model", "https://techcrunch.com/a", "TechCrunch")])
    monkeypatch.setattr(bot, "fetch_article", lambda u: (ARTICLE + " The model was reportedly leaked.", "", "t"))
    assert bot.post_one(st, ds, False, False) is False
    assert ds["stats"]["rejects"].get("unconfirmed") == 1


def test_company_and_corroborated_sources_rank_before_single_outlet():
    cs = [dict(tier="press", solo=True), dict(tier="press"), dict(tier="primary")]
    assert [bot._source_rank(c) for c in cs] == [2, 1, 0]


def test_weekly_term_explainer_posts_from_wikipedia_text(tgm, pipeline, state, monkeypatch):
    st, ds = state
    text = ARTICLE + " A large language model is a model trained on text. " * 3
    monkeypatch.setattr(bot, "wiki_extract", lambda title: (text, "https://en.wikipedia.org/wiki/Large_language_model"))
    pick = dict(PICK, headline="AI explained: Large language models",
                summary="Acme Labs announced Orion-2, a language model with a 200,000 token context window.",
                key_detail="The company said Orion-2 scored 81.5% on the MMLU benchmark in internal tests.")
    monkeypatch.setattr(bot, "write_post", lambda c, a, k="news": dict(pick))
    assert bot.run_slot("term", st, ds, False, False) is True
    cap = tgm.photos[-1]["caption"]
    assert "AI term explained" in cap and "#Explainer" in cap and "Read more" in cap
    assert "summarised from the Wikipedia article" in cap
    assert ds["posts"][-1]["kind"] == "term"


def test_term_lane_skips_used_terms_and_missing_pages(tgm, pipeline, state, monkeypatch):
    st, ds = state
    st["posted_urls"].append("https://en.wikipedia.org/wiki/Large_language_model")
    asked = []
    monkeypatch.setattr(bot, "TERMS", [("LLM", "Large language model"), ("Gone", "Missing page"), ("Next", "Next one")])

    def fake(title):
        asked.append(title)
        return ("", "") if title == "Missing page" else (ARTICLE, "https://en.wikipedia.org/wiki/" + title.replace(" ", "_"))
    monkeypatch.setattr(bot, "wiki_extract", fake)
    monkeypatch.setattr(bot, "post_one", lambda *a: False)
    bot.post_term(st, ds, False, False)
    assert asked == ["Large language model", "Missing page", "Next one"]
    assert bot.norm_url("https://en.wikipedia.org/wiki/Next_one") in set(st["posted_urls"])


# ---------- news pipeline ----------
def test_post_one_posts_card_records_state_and_archive(tgm, pipeline, state, tmp_path):
    st, ds = state
    pipeline([cand()])
    assert bot.post_one(st, ds, False, False) is True
    assert len(tgm.photos) == 1
    cap = tgm.photos[0]["caption"]
    assert "#Models" in cap and "Company announcement" in cap           # trust badge present
    assert "openai.com/index/orion" in tgm.photos[0]["reply_markup"]    # source button
    # share button added afterwards because the channel is public
    method, payload = tgm.calls[-1]
    assert method == "editMessageReplyMarkup"
    row = payload["reply_markup"]["inline_keyboard"][0]
    assert [b["text"] for b in row] == ["🔗 Read the source", "📤 Share"]
    assert "t.me/share/url" in row[1]["url"] and "t.me%2Flive%2F" in row[1]["url"]
    # state + archive
    assert ds["posts"][0]["company"] == "OpenAI" and ds["posts"][0]["message_id"]
    arch = bot.load_archive()
    assert len(arch) == 1 and arch[0]["headline"] == PICK["headline"] and arch[0]["tg"].startswith("https://t.me/live/")
    assert bot.ARCHIVE_DIRTY is True


def test_rejected_story_is_not_posted_and_never_retried(tgm, pipeline, state, monkeypatch):
    st, ds = state
    pipeline([cand()])
    monkeypatch.setattr(bot, "judge_post", lambda p, a: {"all_supported": False, "issues": ["exaggerated"]})
    assert bot.post_one(st, ds, False, False) is False
    assert tgm.photos == [] and ds["stats"]["rejects"] == {"judge": 1}
    assert bot.norm_url("https://openai.com/index/orion") in st["rejected"]
    assert bot.post_one(st, ds, False, False) is False                    # not retried
    assert ds["stats"]["no_cands"] == 1


def test_press_story_needs_second_publisher_when_rule_is_all(tgm, pipeline, state, monkeypatch):
    monkeypatch.setattr(bot, "TWO_SOURCE_RULE", "all")
    st, ds = state
    pipeline([cand("Startup unveils model", "https://techcrunch.com/a", "TechCrunch")])
    assert bot.post_one(st, ds, False, False) is False
    pipeline([cand("Startup unveils robot model today", "https://techcrunch.com/a", "TechCrunch"),
              cand("Startup unveils robot model in launch", "https://theverge.com/b", "The Verge")])
    assert bot.post_one(st, ds, False, False) is True
    assert "Reported by 2 independent outlets" in tgm.photos[-1]["caption"]


def test_same_story_from_other_outlet_is_not_reposted(tgm, pipeline, state):
    st, ds = state
    pipeline([cand()])
    assert bot.post_one(st, ds, False, False)
    pipeline([cand("Acme Labs unveils Orion-2 language model", "https://techcrunch.com/o", "TechCrunch"),
              cand("Acme Labs unveils Orion-2 language model today", "https://theverge.com/o", "The Verge")])
    assert bot.post_one(st, ds, False, False) is False


def test_company_diversity_guard(tgm, pipeline, state, monkeypatch):
    st, ds = state
    monkeypatch.setattr(bot, "MAX_PER_COMPANY", 2)
    ds["posts"] += [{"company": "OpenAI"}, {"company": "OpenAI"}]
    pipeline([cand("OpenAI ships another model", "https://openai.com/index/c")])
    assert bot.post_one(st, ds, False, False) is False                    # guard skips a third OpenAI post
    monkeypatch.setenv("MAX_PER_COMPANY", "3")
    monkeypatch.setattr(bot, "MAX_PER_COMPANY", 3)
    assert bot.post_one(st, ds, False, False) is True


def test_staging_posts_to_staging_with_evidence_and_not_archived(tgm, pipeline, state, monkeypatch):
    st, ds = state
    monkeypatch.setenv("POST_TARGET", "staging")
    pipeline([cand()])
    assert bot.post_one(st, ds, False, False)
    assert tgm.photos[0]["chat_id"] == "-100123"
    assert any(m == "sendMessage" and "STAGING" in p["text"] for m, p in tgm.calls)
    assert bot.load_archive() == []                                        # staging never reaches the public site


def test_staging_without_channel_secret_fails_safe(monkeypatch):
    monkeypatch.setenv("POST_TARGET", "staging")
    monkeypatch.delenv("TELEGRAM_CHANNEL_STAGING")
    with pytest.raises(RuntimeError):
        bot.target_channel()


def test_long_caption_falls_back_to_text(tgm):
    long = dict(PICK, summary="Acme Labs said Orion-2 has a 200,000 token context window. " * 30)
    text = bot.build_post(long, cand(), "2026-12-19", None)
    bot.send_telegram(text, "https://x.io", False, b"png")
    assert tgm.photos == [] and tgm.methods()[0] == "sendMessage"


def test_trust_badges():
    assert "Company announcement" in bot.trust_badge("news", cand())
    assert "2 independent outlets" in bot.trust_badge("news", dict(cand(url="https://wired.com/x"), also=cand()))
    assert "preprint" in bot.trust_badge("paper", {"url": "https://arxiv.org/abs/1"})
    assert "Open-source" in bot.trust_badge("tool", {"url": "https://github.com/a/b"})


# ---------- lanes ----------
def test_breaking_lane_freshness_cap_and_allowlist(tgm, pipeline, state, monkeypatch):
    st, ds = state
    now = time.time()
    fresh = cand("OpenAI releases Nova-9 model", "https://openai.com/index/nova", ts=now - 1800)
    old = cand("Old OpenAI customer story", "https://openai.com/index/old", ts=now - 9 * 3600)
    press = cand("Press story", "https://techcrunch.com/x", "TechCrunch", ts=now - 600)
    offered = []
    monkeypatch.setattr(bot, "pick_major", lambda c: offered.append([x["title"] for x in c]) or 0)
    pipeline([fresh, old, press])
    assert bot.run_breaking(st, ds, False) is True
    assert offered == [["OpenAI releases Nova-9 model"]]
    assert "BREAKING" in tgm.photos[0]["caption"] and ds["breaking"] == 1
    pipeline([cand("OpenAI Gamma-10 research release", "https://openai.com/index/g", ts=now - 60)])
    assert bot.run_breaking(st, ds, False) is True
    pipeline([cand("OpenAI Delta-11 launch", "https://openai.com/index/d", ts=now - 60)])
    assert bot.run_breaking(st, ds, False) is False                       # capped at 2/day


def test_paper_lane_uses_abstract_and_marks_preprint(tgm, state, monkeypatch):
    st, ds = state
    abstract = ("We propose Fastlearn, a method that trains small language models faster. The authors report "
                "that Fastlearn reduces training time by 40% on standard benchmarks. Experiments on three "
                "datasets show consistent gains over baselines, and the code is released publicly. ") * 2
    monkeypatch.setattr(bot, "get_paper_candidates", lambda: [
        {"title": "Fastlearn: faster training", "url": "https://arxiv.org/abs/2612.00001", "source": "arXiv",
         "text": abstract, "date": "2026-12-18", "score": 9, "snippet": ""}])
    monkeypatch.setattr(bot, "rank_candidates", lambda c, k="news": [0])
    pick = dict(headline="Fastlearn speeds up small model training", category="Research", hashtags=["Research"],
                summary="The authors report that Fastlearn reduces training time by 40% on standard benchmarks.",
                key_detail="The code is released publicly.",
                claims=[{"text": "x", "quote": "Fastlearn reduces training time by 40% on standard benchmarks"}])
    monkeypatch.setattr(bot, "write_post", lambda c, a, k="news": dict(pick))
    monkeypatch.setattr(bot, "judge_post", lambda p, a: {"all_supported": True, "issues": []})
    assert bot.post_paper(st, ds, False, False) is True
    cap = tgm.photos[0]["caption"]
    assert "Paper in plain words" in cap and "peer review not confirmed" in cap
    assert ds["posts"][0]["kind"] == "paper"


def test_tool_lane_template_only(tgm, state, monkeypatch):
    st, ds = state
    monkeypatch.setattr(bot, "get_tool_candidates", lambda days=21: [
        {"title": "owner/agent-kit", "url": "https://github.com/owner/agent-kit", "source": "GitHub",
         "desc": "A lightweight toolkit for building AI agents in Python", "stars": 1820, "lang": "Python",
         "license": "MIT", "date": "2026-12-05", "score": 1820}])
    monkeypatch.setattr(bot, "gemini_json", lambda p, t=0.2: {"index": 0})
    assert bot.post_tool(st, ds, False, False) is True
    cap = tgm.photos[0]["caption"]
    assert "1,820 stars" in cap and "review it before running" in cap and "Open-source project" in cap


def test_special_slot_falls_back_to_news(tgm, pipeline, state, monkeypatch):
    st, ds = state
    monkeypatch.setattr(bot, "get_paper_candidates", lambda: [])
    pipeline([cand()])
    assert bot.run_slot("paper", st, ds, False, False) is True
    assert ds["posts"][0]["kind"] == "news"


# ---------- recaps ----------
def _posts(ds, n=5):
    for i in range(n):
        ds["posts"].append({"headline": f"Story number {i} about models", "url": f"https://openai.com/s{i}",
                            "source": "OpenAI", "category": "Models", "kind": "news", "message_id": i,
                            "chat": "@live"})


def test_digest_skips_retracted_and_needs_two_posts(tgm, state):
    st, ds = state
    _posts(ds, 3)
    ds["posts"][0]["retracted"] = True
    assert bot.post_digest(st, ds, "19 Dec", False) is True
    text = [p["text"] for m, p in tgm.calls if m == "sendMessage"][0]
    assert "Story number 0" not in text and "Story number 1" in text
    st2, ds2 = bot.load_state(), bot.day_state(bot.load_state(), "2026-12-20")
    assert bot.post_digest(st2, ds2, "20 Dec", False) is False


def test_weekly_has_poll_and_invite(tgm, state, monkeypatch):
    st, ds = state
    _posts(ds, 6)
    monkeypatch.setattr(bot, "gemini_json", lambda p, t=0.2: {"top": [0, 1, 2, 3, 4, 5]})
    assert bot.post_weekly(st, datetime(2026, 12, 20, 20, 10, tzinfo=bot.TZ), False) is True
    text = [p["text"] for m, p in tgm.calls if m == "sendMessage"][0]
    assert "Week in AI" in text and "https://t.me/live" in text
    poll = [p for m, p in tgm.calls if m == "sendPoll"][0]
    assert poll["is_anonymous"] is True and len(poll["options"]) == 4
    assert st["weekly"] == "2026-W51"


# ---------- retract / correct / archive ----------
def test_retract_and_correction_update_archive_and_site(tgm, pipeline, state, monkeypatch):
    st, ds = state
    monkeypatch.setenv("SITE_URL", "https://example.github.io/x")
    pipeline([cand()])
    bot.post_one(st, ds, False, False)
    bot.correct(st, "last", "The window is 128,000 tokens.", False)
    assert tgm.calls[-1][0] == "sendMessage" and "Correction" in tgm.calls[-1][1]["text"]
    assert bot.load_archive()[0]["corrections"][0]["note"] == "The window is 128,000 tokens."
    assert "128,000 tokens" in (bot.SITE_DIR / "corrections.html").read_text()
    monkeypatch.setenv("NOTE", "Source retracted it.")
    bot.retract(st, "https://openai.com/index/orion", False)
    assert "deleteMessage" in tgm.methods() and ds["posts"][0]["retracted"]
    entry = bot.load_archive()[0]
    assert entry["removed"] and "summary" not in entry and entry["reason"] == "Source retracted it."
    assert PICK["headline"] in (bot.SITE_DIR / "corrections.html").read_text()
    assert PICK["summary"] not in (bot.SITE_DIR / "index.html").read_text()


def test_site_rebuilt_at_end_of_main(tgm, pipeline, monkeypatch):
    fake_now(monkeypatch, 2026, 12, 19, 23, 0)
    st = bot.load_state(); ds = bot.day_state(st, "2026-12-19"); ds["done"] = list(range(6)); ds["digest"] = True
    st["last_post_ts"] = time.time(); bot.save_state(st)
    monkeypatch.setattr(bot, "gather", lambda s, breaking_only=False: [])
    monkeypatch.setattr(bot, "ARCHIVE_DIRTY", True)
    bot.main()
    assert (bot.SITE_DIR / "index.html").exists() and (bot.SITE_DIR / "feed.xml").exists()


# ---------- main scheduler ----------
@pytest.mark.parametrize("when,expect", [
    ((2026, 12, 22, 22, 10), "Today in AI"),
    ((2026, 12, 20, 20, 30), "Week in AI"),
])
def test_main_recaps(tgm, monkeypatch, when, expect):
    fake_now(monkeypatch, *when)
    day = f"{when[0]}-{when[1]:02d}-{when[2]:02d}"
    st = bot.load_state(); ds = bot.day_state(st, day); _posts(ds, 5); ds["done"] = list(range(6))
    st["last_post_ts"] = time.time(); bot.save_state(st)
    monkeypatch.setattr(bot, "gather", lambda s, breaking_only=False: [])
    monkeypatch.setattr(bot, "gemini_json", lambda p, t=0.2: {"top": [0, 1, 2, 3, 4]})
    bot.main()
    texts = [p["text"] for m, p in tgm.calls if m == "sendMessage"]
    assert any(expect in t for t in texts)


def test_main_sunday_skips_daily_digest_after_weekly(tgm, monkeypatch):
    fake_now(monkeypatch, 2026, 12, 20, 22, 10)
    st = bot.load_state(); ds = bot.day_state(st, "2026-12-20"); _posts(ds, 5); ds["done"] = list(range(6))
    st["weekly"] = "2026-W51"; st["last_post_ts"] = time.time(); bot.save_state(st)
    monkeypatch.setattr(bot, "gather", lambda s, breaking_only=False: [])
    bot.main()
    assert tgm.calls == []


def test_stale_alert(tgm):
    st = {"last_post_ts": time.time() - 30 * 3600}
    bot.check_stale(st, time.time(), False)
    assert tgm.alerts and "No post" in tgm.alerts[0]
    tgm.alerts.clear()
    bot.check_stale(st, time.time(), False)                                # not repeated within 12h
    assert tgm.alerts == []


def test_gemini_model_fallback(monkeypatch):
    calls = []

    class R:
        def __init__(s, c, j=None): s.status_code, s._j, s.text = c, j, "x"
        def raise_for_status(s): pass
        def json(s): return s._j

    def post(url, **kw):
        calls.append(url.split("models/")[1].split(":")[0])
        return R(404) if len(calls) == 1 else R(200, {"candidates": [{"content": {"parts": [{"text": '{"ok": 1}'}]}}]})
    monkeypatch.setattr(bot.requests, "post", post)
    assert bot.gemini_json("x") == {"ok": 1}
    assert calls == ["gemini-flash-latest", "gemini-flash-lite-latest"]


def test_page_source_baseline_then_new_only(monkeypatch):
    st = bot.load_state()
    monkeypatch.setattr(bot, "page_links", lambda n: ["https://www.anthropic.com/news/a", "https://www.anthropic.com/news/b"])
    assert bot.get_page_source("Anthropic", st) == []                      # first scan = baseline only
    monkeypatch.setattr(bot, "page_links", lambda n: ["https://www.anthropic.com/news/a",
                                                      "https://www.anthropic.com/news/b",
                                                      "https://www.anthropic.com/news/new"])
    monkeypatch.setattr(bot, "fetch_article", lambda u: ("x", "2026-12-19", "Claude new model launches"))
    items = bot.get_page_source("Anthropic", st)
    assert [i["title"] for i in items] == ["Claude new model launches"]


def test_general_feed_keyword_filter():
    assert bot.AI_WORDS.search("Startup raises funds for AI chatbot")
    assert not bot.AI_WORDS.search("Sensex closes higher on banking rally")


# ---------- failure alerts ----------
@pytest.mark.parametrize("msg,code", [
    ("All Gemini models failed. Last: gemini-2.5-flash: HTTP 429 RESOURCE_EXHAUSTED quota", "gemini_quota"),
    ("All Gemini models failed. Last: x: HTTP 400 API key not valid. Please pass a valid API key", "gemini_key"),
    ("All Gemini models failed. Last: x: 403 PERMISSION_DENIED", "gemini_key"),
    ("All Gemini models failed. Last: x: HTTP 404 model not found", "gemini_model"),
    ("Telegram sendMessage error 401: Unauthorized", "telegram_token"),
    ("Telegram sendPhoto error 403: Forbidden: bot is not a member of the channel chat", "telegram_access"),
    ("Telegram sendMessage error 400: Bad Request: chat not found", "telegram_access"),
    ("something odd", "unknown"),
])
def test_diagnose(msg, code):
    assert bot.diagnose(msg)[0] == code


def test_quota_failure_sends_one_plain_alert_and_keeps_run_green(tgm, pipeline, monkeypatch):
    fake_now(monkeypatch, 2026, 12, 21, 12, 0)
    pipeline([cand()])

    def boom(c, k="news"):
        raise RuntimeError("All Gemini models failed. Last: m: HTTP 429 RESOURCE_EXHAUSTED")
    monkeypatch.setattr(bot, "rank_candidates", boom)
    monkeypatch.setattr(bot, "pick_major", boom)
    assert bot.main() == 0
    assert len(tgm.alerts) == 1 and "quota" in tgm.alerts[0].lower() and "aistudio" in tgm.alerts[0]
    assert bot.main() == 0                                      # next run: same problem, no alert spam
    assert len(tgm.alerts) == 1
    assert "gemini_quota" in bot.load_state()["alert_log"]


def test_failure_exits_nonzero_when_alert_cannot_be_delivered(monkeypatch, tgm):
    fake_now(monkeypatch, 2026, 12, 21, 12, 0)
    monkeypatch.setattr(bot, "gather", lambda s, breaking_only=False: (_ for _ in ()).throw(
        RuntimeError("Telegram sendMessage error 401: Unauthorized")))
    monkeypatch.setattr(bot, "send_alert", lambda t: False)      # e.g. the bot token itself is dead
    assert bot.main() == 1                                       # red run -> GitHub emails the owner


def test_gemini_429_error_keeps_response_body(monkeypatch):
    class R:
        status_code, text = 429, "RESOURCE_EXHAUSTED daily quota"
    monkeypatch.setattr(bot.requests, "post", lambda *a, **k: R())
    monkeypatch.setattr(bot.time, "sleep", lambda s: None)
    with pytest.raises(RuntimeError) as ei:
        bot.gemini_json("x")
    assert bot.diagnose(str(ei.value))[0] == "gemini_quota"


def test_hashtags_are_not_duplicated():
    p = dict(PICK, hashtags=["OpenAI", "ChatGPT", "AI"])
    text = bot.build_post(p, cand(), "2026-12-19", None)
    assert text.count("#AI") == 1 and "#OpenAI #ChatGPT #AI" in text
    p2 = dict(PICK, hashtags=["Robots", "ai", "Robots"])
    assert "#Robots #ai" in bot.build_post(p2, cand(), "2026-12-19", None)


@pytest.mark.parametrize("title,promo", [
    ("Build a self-correcting Text-to-SQL agent with semantic caching on Amazon Bedrock", True),
    ("How Zuora uses Amazon Bedrock AgentCore for agent RL", True),
    ("How Nice One built AI-powered Arabic product search", True),
    ("Cohere and Aleph Alpha complete business combination", False),
    ("Introducing GPT-6", False),
    ("Zuora uses Amazon Bedrock AgentCore for agent RL", True),
    ("Anthropic signs a chip deal with Amazon", False),
    ("OpenAI models arrive on AWS", False),
    ("Google launches Gemini 4 with a longer context window", False),
    ("Congress passes legislation to restrict AI chip sales to China", False),
])
def test_vendor_tutorials_are_not_news(title, promo):
    assert bot.is_promo(title) is promo


def test_promo_only_pool_posts_nothing(tgm, pipeline, state):
    st, ds = state
    pipeline([cand(title="Build an agent with Amazon Bedrock", url="https://aws.amazon.com/blogs/machine-learning/x")])
    assert not bot.post_one(st, ds, False, False) and tgm.photos == []


# ---------- slow news days ----------
def test_same_empty_headline_list_is_not_sent_to_gemini_twice(tgm, pipeline, state, monkeypatch):
    st, ds = state
    pipeline([cand("Startup unveils model", "https://techcrunch.com/a", "TechCrunch")])
    asked = []
    monkeypatch.setattr(bot, "rank_candidates", lambda c, k="news": asked.append(len(c)) or [])
    assert not bot.post_one(st, ds, False, False) and not bot.post_one(st, ds, False, False)
    assert asked == [1]
    monkeypatch.setattr(bot, "gather", lambda s, breaking_only=False: [
        cand("Startup unveils model", "https://techcrunch.com/a", "TechCrunch"),
        cand("Lab opens robot school", "https://techcrunch.com/b", "TechCrunch")])
    bot.post_one(st, ds, False, False)
    assert asked == [1, 2]                                       # a new headline is looked at


def test_filler_posts_tool_then_term_once_a_day(state, monkeypatch):
    st, ds = state
    ds["posts"].clear()
    done = []
    for k in ("tool", "term"):
        monkeypatch.setattr(bot, f"post_{k}", lambda s, d, *a, k=k: done.append(k) or d["posts"].append({"kind": k}) or True)
    plan = [(480, "news"), (600, "paper")]
    assert bot.post_filler(st, ds, plan, False, False) and bot.post_filler(st, ds, plan, False, False)
    assert not bot.post_filler(st, ds, plan, False, False) and done == ["tool", "term"]
    ds["posts"].clear()
    done.clear()
    bot.post_filler(st, ds, plan + [(700, "tool")], False, False)
    assert done == ["term"]                                      # that day has its own tool slot


def test_filler_failure_never_stops_the_run(state, monkeypatch):
    st, ds = state
    ds["posts"].clear()
    boom = lambda *a: (_ for _ in ()).throw(RuntimeError("github down"))  # noqa: E731
    monkeypatch.setattr(bot, "post_tool", boom)
    monkeypatch.setattr(bot, "post_term", boom)
    assert bot.post_filler(st, ds, [], False, False) is False


def test_daily_quota_is_not_retried_but_minute_quota_is(monkeypatch):
    calls = []

    class R:
        status_code = 429
        def __init__(s, t): s.text = t
    monkeypatch.setattr(bot.time, "sleep", lambda s: None)
    monkeypatch.setattr(bot, "QUOTA_USED_UP", set())
    monkeypatch.setattr(bot, "GEMINI_MODELS", ["m1"])
    monkeypatch.setattr(bot.requests, "post", lambda u, **k: calls.append(u) or R("GenerateRequestsPerMinute"))
    with pytest.raises(RuntimeError):
        bot.gemini_json("x")
    assert len(calls) == 4
    monkeypatch.setattr(bot.requests, "post", lambda u, **k: calls.append(u) or R("GenerateRequestsPerDayPerProject"))
    for _ in range(2):
        with pytest.raises(RuntimeError) as ei:
            bot.gemini_json("x")
        assert bot.diagnose(str(ei.value))[0] == "gemini_quota"
    assert len(calls) == 5


# ---------- thin day alert, digest link, new sources ----------
def test_low_posts_alert_once_late_evening(tgm, state):
    st, ds = state
    ds["posts"].clear()
    _posts(ds, 2)
    tgm.alerts.clear()
    bot.check_low_posts(ds, 22 * 60, False)
    assert tgm.alerts == []                                      # too early
    bot.check_low_posts(ds, 22 * 60 + 30, False)
    bot.check_low_posts(ds, 23 * 60, False)
    assert len(tgm.alerts) == 1 and "Only 2 post" in str(tgm.alerts[0])


def test_no_low_posts_alert_on_a_normal_day(tgm, state):
    st, ds = state
    ds["posts"].clear()
    _posts(ds, 3)
    tgm.alerts.clear()
    bot.check_low_posts(ds, 23 * 60, False)
    assert tgm.alerts == []


def test_digest_has_whatsapp_link(state):
    st, ds = state
    _posts(ds, 3)
    assert bot.WHATSAPP_URL in bot.build_digest(ds["posts"], "29 Dec")


def test_new_sources_are_allowlisted():
    for u in ("https://spectrum.ieee.org/x", "https://siliconangle.com/x", "https://www.engadget.com/x"):
        assert bot.tier_of(u) == "press"
    assert bot.tier_of("https://research.google/blog/x") == "primary"
    assert bot.company_of("A new method", "https://research.google/blog/x") == "Google"
