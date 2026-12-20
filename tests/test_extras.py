from datetime import datetime

import bot
import extras

NOW = datetime(2026, 12, 25, 18, 40, tzinfo=bot.TZ)          # a Friday


def entry(i, day="2026-12-25", kind="news"):
    return {"id": f"x{i}", "date": day, "kind": kind, "headline": f"Acme Labs launches Orion-{i}",
            "summary": f"Acme Labs said Orion-{i} has a 200,000 token context window.",
            "key_detail": "The company said it scored 81.5% on MMLU.", "source": "OpenAI",
            "url": f"https://openai.com/index/o{i}", "category": "Models"}


def setup(monkeypatch, entries, reply):
    monkeypatch.setattr(bot, "load_archive", lambda: entries)
    monkeypatch.setattr(bot, "gemini_json", lambda prompt, t=0.2: reply if not callable(reply) else reply(prompt))


def test_number_of_the_day_posts_a_grounded_card(tgm, monkeypatch, state):
    st, ds = state
    setup(monkeypatch, [entry(1), entry(2)], lambda p: {"ok": True} if "strict editor" in p else
          {"index": 0, "number": "200,000", "label": "token context window"})
    assert extras.post_number(bot, st, ds, NOW, 18 * 60 + 40, False) == "done"
    cap = tgm.photos[-1]["caption"]
    assert "Number of the day" in cap and "200,000" in cap and "The story:" in cap
    assert "Acme Labs launches Orion-1" in cap and "Acme Labs said Orion-1 has a 200,000 token" in cap


def test_number_line_that_reads_cut_off_is_rejected(tgm, monkeypatch, state):
    st, ds = state
    setup(monkeypatch, [entry(1), entry(2)], lambda p: {"ok": False} if "strict editor" in p else
          {"index": 0, "number": "200,000", "label": "token context"})
    assert extras.post_number(bot, st, ds, NOW, 18 * 60 + 40, False) == "skip"
    assert not tgm.photos


def test_number_not_in_post_is_rejected_and_needs_two_posts(tgm, monkeypatch, state):
    st, ds = state
    setup(monkeypatch, [entry(1), entry(2)], {"index": 0, "number": "500,000", "label": "token context window"})
    assert extras.post_number(bot, st, ds, NOW, 18 * 60 + 40, False) == "skip"
    setup(monkeypatch, [entry(1)], {"index": 0, "number": "200,000", "label": "x"})
    assert extras.post_number(bot, st, ds, NOW, 18 * 60 + 40, False) == "wait"
    assert extras.post_number(bot, st, ds, NOW, 21 * 60, False) == "skip"
    assert not tgm.photos


QUIZ = {"question": "How big is the Orion-1 context window?", "options": ["200,000 tokens", "81.5 tokens", "200,000 words", "81.5 words"],
        "correct": 0, "explanation": "Acme Labs said Orion-1 has a 200,000 token context window."}


def test_quiz_posts_poll_with_correct_answer_and_source(tgm, monkeypatch, state):
    st, ds = state
    es = [entry(i, "2026-12-2%d" % (i % 5)) for i in range(1, 6)]
    seen = {"n": 0}

    def reply(prompt):
        seen["n"] += 1
        return {"valid": True} if "fact-checker" in prompt else dict(QUIZ, question=QUIZ["question"].replace("Orion-1", "Orion-%s" % prompt.split("Orion-")[1][0]),
                                                                         explanation=QUIZ["explanation"].replace("Orion-1", "Orion-%s" % prompt.split("Orion-")[1][0]))
    setup(monkeypatch, es, reply)
    assert extras.post_quiz(bot, st, ds, NOW, 18 * 60, False) == "done"
    method, payload = next((m, p) for m, p in tgm.calls if m == "sendPoll")
    assert payload["type"] == "quiz" and payload["correct_option_id"] == 0 and len(payload["options"]) == 4
    assert any(m == "sendMessage" and "This quiz comes from" in p["text"] for m, p in tgm.calls)


def test_quiz_rejected_when_options_invent_numbers_or_judge_fails(tgm, monkeypatch, state):
    st, ds = state
    es = [entry(i) for i in range(1, 6)]
    bad = dict(QUIZ, options=["200,000 tokens", "999,999 tokens", "5 tokens", "9 tokens"])
    setup(monkeypatch, es, lambda p: {"valid": True} if "fact-checker" in p else bad)
    assert extras.post_quiz(bot, st, ds, NOW, 18 * 60, False) == "skip"
    setup(monkeypatch, es, lambda p: {"valid": False} if "fact-checker" in p else dict(QUIZ, question="What is Orion-1?"))
    assert extras.post_quiz(bot, st, ds, NOW, 18 * 60, False) == "skip"
    assert not any(m == "sendPoll" for m, _ in tgm.calls)


def test_spotlight_lists_the_busiest_company_from_published_posts(tgm, state):
    st, ds = state
    day = st["days"].setdefault("2026-12-23", {"posts": []})
    day["posts"] = [{"headline": "OpenAI ships A", "url": "https://x/a", "source": "OpenAI", "category": "Models",
                     "kind": "news", "company": "OpenAI"},
                    {"headline": "OpenAI ships B", "url": "https://x/b", "source": "OpenAI", "category": "Tools",
                     "kind": "news", "company": "OpenAI"},
                    {"headline": "Google ships C", "url": "https://x/c", "source": "Google", "category": "Models",
                     "kind": "news", "company": "Google"}]
    sun = datetime(2026, 12, 27, 18, 50, tzinfo=bot.TZ)
    assert extras.post_spotlight(bot, st, ds, sun, 18 * 60 + 50, False) == "done"
    sent = next(p["text"] for m, p in tgm.calls if m == "sendMessage")
    assert "Company spotlight: OpenAI" in sent and "OpenAI ships A" in sent and "Google ships C" not in sent


def test_run_due_runs_each_extra_once_per_day_and_respects_weekdays(tgm, monkeypatch, state):
    st, ds = state
    calls = []
    monkeypatch.setattr(extras, "RUNNERS", {"number": lambda *a: calls.append("number") or "done",
                                            "quiz": lambda *a: calls.append("quiz") or "done",
                                            "spotlight": lambda *a: calls.append("spotlight") or "done"})
    assert extras.run_due(bot, st, ds, NOW, 17 * 60, False) is False                 # nothing due before 17:45
    assert extras.run_due(bot, st, ds, NOW, 17 * 60 + 50, False) is True            # Friday quiz
    assert extras.run_due(bot, st, ds, NOW, 18 * 60 + 40, False) is True            # then number of the day
    assert extras.run_due(bot, st, ds, NOW, 18 * 60 + 50, False) is False           # spotlight is Sunday only
    assert calls == ["quiz", "number"]
    assert extras.run_due(bot, st, ds, NOW, 23 * 60, False) is False
    assert ds["extras"] == ["quiz", "number"]


def test_extra_that_misses_its_window_is_skipped_for_the_day(state, monkeypatch):
    st, ds = state
    monkeypatch.setattr(extras, "RUNNERS", {"number": lambda *a: "done", "quiz": lambda *a: "done", "spotlight": lambda *a: "done"})
    assert extras.run_due(bot, st, ds, NOW, 23 * 60 + 30, False) is False
    assert "number" in ds["extras"]


def test_weekly_roundup_has_crosspromo_unless_switched_off(tgm, monkeypatch, state):
    st, ds = state
    for d in ("2026-12-21", "2026-12-22"):
        st["days"][d] = {"posts": [{"headline": f"H{d}{i}", "url": f"https://x/{d}{i}", "source": "S",
                                    "category": "Models"} for i in range(3)]}
    monkeypatch.setattr(bot, "gemini_json", lambda *a, **k: {"top": [0, 1, 2, 3]})
    bot.post_weekly(st, NOW, False)
    sent = [p.get("text", "") for m, p in tgm.calls] + [p["caption"] for p in tgm.photos]
    assert any("WarTech Daily" in s for s in sent)
    tgm.calls.clear(); tgm.photos.clear()
    monkeypatch.setattr(bot, "CROSSPROMO_LINE", "off")
    st["weekly"] = None
    bot.post_weekly(st, NOW, False)
    sent = [p.get("text", "") for m, p in tgm.calls] + [p["caption"] for p in tgm.photos]
    assert sent and not any("WarTech Daily" in s for s in sent)
