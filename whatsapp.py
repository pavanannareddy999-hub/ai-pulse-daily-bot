"""WhatsApp-ready copies of the day's best posts, sent privately to the owner on Telegram.

WhatsApp has no official API for posting to Channels, so the last step (paste into the channel) stays manual.
This makes no Gemini calls and never touches a WhatsApp account. A failure here never affects the Telegram channel.
"""
import html
import os
import re

DAYPARTS = (13 * 60, 18 * 60)       # before 13:00 / 13:00-18:00 / after 18:00: one scheduled story from each


def per_day() -> int:
    """Repo variable WHATSAPP_PER_DAY (default 3, 0 = off)."""
    try:
        return max(0, int(os.getenv("WHATSAPP_PER_DAY") or 3))
    except ValueError:
        return 3


def daypart(now_min: int) -> int:
    return sum(now_min >= t for t in DAYPARTS)


def wanted(ds: dict, kind: str, now_min: int) -> bool:
    """Breaking news always qualifies; scheduled news once per part of the day (freely if the limit is above 3)."""
    sent = ds.get("whatsapp", [])
    if kind not in ("news", "breaking") or len(sent) >= per_day():
        return False
    return kind == "breaking" or per_day() > 3 or daypart(now_min) not in sent


def plain(s: str) -> str:
    """Drop characters WhatsApp would read as formatting."""
    return re.sub(r"\s+", " ", re.sub(r"[*~`]", "", s or "")).strip()


def build_text(bot, post: dict) -> str:
    emoji = bot.CATEGORIES.get(post.get("category"), "📰")
    head = "🚨 *BREAKING* · " if post.get("kind") == "breaking" else ""
    parts = [f"{head}{emoji} *{plain(post['headline'])}*", "", plain(post.get("summary"))]
    if post.get("key_detail"):
        parts += ["", f"📌 {plain(post['key_detail'])}"]
    parts += ["", f"🔗 Source: {plain(post['source'])}", post["url"]]
    if post.get("also"):
        parts.append(f"✅ Also reported by: {plain(post['also']['source'])}")
    if post.get("badge"):
        parts.append(plain(post["badge"]))
    if bot.channel_link():
        parts += ["", f"📢 More AI news on Telegram: {bot.channel_link()}"]
    return "\n".join(parts)


def send(bot, post: dict, image: bytes | None) -> bool:
    """DM the owner: image + caption in a code block, so one tap copies the whole text."""
    chat, tok = os.getenv("ALERT_CHAT_ID"), os.getenv("TELEGRAM_BOT_TOKEN")
    if not (chat and tok):
        bot.log("WhatsApp copy skipped: ALERT_CHAT_ID is not set")
        return False
    text = build_text(bot, post)
    body = f"<pre>{html.escape(text, quote=False)}</pre>"
    api = f"https://api.telegram.org/bot{tok}/"
    if image and bot.visible_len(body) <= 1024:
        r = bot.requests.post(api + "sendPhoto", timeout=60, files={"photo": ("card.png", image, "image/png")},
                              data={"chat_id": chat, "caption": body, "parse_mode": "HTML"})
    else:
        if image:
            bot.requests.post(api + "sendPhoto", timeout=60, files={"photo": ("card.png", image, "image/png")},
                              data={"chat_id": chat})
        r = bot.requests.post(api + "sendMessage", timeout=30, json={
            "chat_id": chat, "text": body, "parse_mode": "HTML", "link_preview_options": {"is_disabled": True}})
    if not r.ok:
        bot.log("WhatsApp copy failed:", r.status_code, r.text[:200])
    return bool(r.ok)


def offer(bot, ds: dict, post: dict, image: bytes | None):
    """Called right after a post went live. Uses up a daily place only if the DM was delivered."""
    try:
        now = bot.datetime.now(bot.TZ)
        now_min = now.hour * 60 + now.minute
        if bot.is_staging() or not wanted(ds, post.get("kind"), now_min):
            return
        if send(bot, post, image):
            ds.setdefault("whatsapp", []).append(-1 if post["kind"] == "breaking" else daypart(now_min))
            ds["posts"][-1]["whatsapp"] = True
            bot.log("  WhatsApp-ready copy sent to you")
    except Exception as e:                      # a bonus; the Telegram post is already out
        bot.log("  WhatsApp copy skipped:", type(e).__name__)


def resend_latest(bot, dry: bool):
    """Mode whatsapp_test: send the newest live news post again, ignoring the daily limit."""
    post = next((e for e in sorted(bot.load_archive(), key=lambda e: -e.get("ts", 0))
                 if e.get("kind") in ("news", "breaking") and not e.get("removed")), None)
    if not post:
        bot.log("WhatsApp test: no news post in the archive yet.")
        return
    if dry:
        bot.log("--- DRY RUN WHATSAPP COPY ---\n" + build_text(bot, post))
        return
    card = bot.safe_card(post["headline"], post.get("category", "Other"), post["source"],
                         "Breaking" if post["kind"] == "breaking" else "")
    if not send(bot, post, card):
        raise RuntimeError("WhatsApp test copy was not delivered. Check ALERT_CHAT_ID and that you pressed /start.")


def announce(bot, dry: bool):
    """Mode whatsapp_announce: post the WhatsApp channel link once in the Telegram channel and pin it."""
    text = ("💬 <b>AI Drop is now on WhatsApp!</b>\nGet the day's top AI stories there, up to 3 a day, each with its "
            f"source.\n👉 {bot.WHATSAPP_URL}")
    if dry:
        bot.log("--- DRY RUN ANNOUNCEMENT ---\n" + text)
        return
    chat = bot.target_channel()
    mid = bot.tg("sendMessage", chat_id=chat, text=text, parse_mode="HTML")["result"]["message_id"]
    try:
        bot.tg("pinChatMessage", chat_id=chat, message_id=mid, disable_notification=True)
        bot.log("Announcement posted and pinned:", bot.post_link(chat, mid) or mid)
    except Exception as e:
        bot.log("Announcement posted but NOT pinned (give the bot 'Pin messages'):", e)
