"""Shared fixtures. Every test runs with NO network: any unmocked HTTP call fails loudly."""
import sys
from datetime import datetime as RealDT
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bot  # noqa: E402
import photos  # noqa: E402

ARTICLE = ("Acme Labs today announced Orion-2, a language model with a 200,000 token context window. "
           "The company said Orion-2 scored 81.5% on the MMLU benchmark in internal tests. ") * 6
PICK = {"headline": "Acme Labs announces Orion-2 model",
        "summary": "Acme Labs said Orion-2 has a 200,000 token context window.",
        "key_detail": "The company said it scored 81.5% on MMLU in internal tests.",
        "category": "Models",
        "claims": [{"text": "x", "quote": "Orion-2 scored 81.5% on the MMLU benchmark in internal tests"}],
        "hashtags": ["Acme", "LLM"]}


def cand(title="Acme Labs announces Orion-2 language model", url="https://openai.com/index/orion",
         source="OpenAI", ts=None, score=90):
    return {"title": title, "url": url, "source": source, "snippet": "", "score": score,
            "date": "19 Dec 2026", "ts": ts}


class FakeTelegram:
    """Records Bot API calls. Messages get incrementing ids starting at 100."""
    def __init__(self):
        self.calls, self.photos, self.dms, self.alerts, self.next_id = [], [], [], [], 100

    def tg(self, method, **payload):
        self.calls.append((method, payload))
        self.next_id += 1
        return {"result": {"message_id": self.next_id}}

    def post(self, url, **kw):
        class R:
            ok, status_code, text = True, 200, ""
            def __init__(s, j): s._j = j
            def json(s): return s._j
        if "sendPhoto" in url:
            self.next_id += 1
            (self.dms if kw["data"]["chat_id"] == "42" else self.photos).append(kw["data"])   # 42 = owner
            return R({"result": {"message_id": self.next_id}})
        return R({"result": {"message_id": 1}})

    def methods(self):
        return [m for m, _ in self.calls]


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    for k, v in dict(TELEGRAM_BOT_TOKEN="t", TELEGRAM_CHANNEL="@live", TELEGRAM_CHANNEL_STAGING="-100123",
                     GEMINI_API_KEY="k", ALERT_CHAT_ID="42", POST_TARGET="live", CHANNEL_HANDLE="@live").items():
        monkeypatch.setenv(k, v)
    for k in ("MODE", "DRY_RUN", "TARGET_POST", "NOTE", "WEBHOOK_URL", "BUTTONDOWN_API_KEY", "SITE_URL",
              "MAX_PER_COMPANY", "TWO_SOURCE_RULE", "PHOTOS", "WHATSAPP_PER_DAY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(bot, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(bot, "SITE_DIR", tmp_path / "docs")
    monkeypatch.setattr(bot, "ARCHIVE_DIRTY", False)
    monkeypatch.chdir(tmp_path)

    def no_net(*a, **k):
        raise AssertionError(f"unmocked network call: {a[:1]}")
    monkeypatch.setattr(bot.requests, "get", no_net)
    monkeypatch.setattr(bot.requests, "post", no_net)
    monkeypatch.setattr(bot, "send_photos", lambda pick, article, mid: None)


@pytest.fixture
def tgm(monkeypatch):
    f = FakeTelegram()
    monkeypatch.setattr(bot, "tg", f.tg)
    monkeypatch.setattr(bot.requests, "post", f.post)
    monkeypatch.setattr(bot, "send_alert", lambda t: f.alerts.append(t) or True)
    return f


@pytest.fixture
def pipeline(monkeypatch):
    """Mocks everything Gemini/network related so the news pipeline runs on fixed data."""
    monkeypatch.setattr(bot, "fetch_article", lambda u: (ARTICLE, "2026-12-19", "t"))
    monkeypatch.setattr(bot, "write_post", lambda c, a, k="news": dict(PICK))
    monkeypatch.setattr(bot, "judge_post", lambda p, a: {"all_supported": True, "issues": []})
    monkeypatch.setattr(bot, "rank_candidates", lambda c, k="news": list(range(len(c))))

    def feed(cands):
        monkeypatch.setattr(bot, "gather", lambda s, breaking_only=False: cands)
    return feed


@pytest.fixture
def state():
    st = bot.load_state()
    return st, bot.day_state(st, "2026-12-19")


def fake_now(monkeypatch, y, mo, d, h, mi):
    class FakeDT(RealDT):
        @classmethod
        def now(cls, tz=None):
            return RealDT(y, mo, d, h, mi, tzinfo=tz)
    monkeypatch.setattr(bot, "datetime", FakeDT)
