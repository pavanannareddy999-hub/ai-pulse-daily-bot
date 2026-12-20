"""Extra recurring posts that keep the channel busy. Every fact comes from posts the bot already published
(its own archive), and every number or name is checked against that text before anything is sent.

  number    daily 18:30     "Number of the day": one figure from today's posts on a branded card
  quiz      Friday 17:45    one-question quiz poll built from a post of the last 7 days
  spotlight Sunday 18:45    what one company shipped this week (headlines and links, no AI-written text)
"""
import html
import io
import random
import re
from datetime import timedelta

WINDOW_MIN = 180                       # an extra still runs up to 3h after its time, then it is skipped for the day

SCHEDULE = [("number", None, 18 * 60 + 30), ("quiz", {4}, 17 * 60 + 45), ("spotlight", {6}, 18 * 60 + 45)]


def _text(e: dict) -> str:
    return " ".join(str(e.get(k, "")) for k in ("headline", "summary", "key_detail"))


def _grounded(b, text: str, source: str) -> list[str]:
    """Numbers and capitalised names in `text` must appear in `source`. Returns the problems found."""
    src = b.norm_text(source)
    probs = [f"number not in post: {n}" for n in b.numbers_in(text) - b.numbers_in(src)]
    probs += [f"name not in post: {e}" for e in b.entities_in(text) if e not in src and not b._stem_in(e, src)]
    return probs


def make_number_card(b, number: str, label: str, footer: str) -> bytes:
    from PIL import Image, ImageDraw, ImageFilter
    W, H = 1280, 720
    accent = b.CAT_COLORS["Models"]
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(10 + 14 * t), int(14 + 22 * t), int(30 + 50 * t)))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([W // 2 - 380, 40, W // 2 + 380, 520], fill=accent + (60,))
    img = Image.alpha_composite(img.convert("RGBA"), glow.filter(ImageFilter.GaussianBlur(100))).convert("RGB")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 16, H], fill=accent)
    d.text((72, 56), b.CHANNEL_NAME.upper(), font=b._font("Bold", 30), fill=(235, 240, 255))
    pf = b._font("Bold", 24)
    w = int(d.textlength("NUMBER OF THE DAY", font=pf)) + 40
    d.rounded_rectangle([72, 128, 72 + w, 174], radius=23, fill=accent)
    d.text((92, 134), "NUMBER OF THE DAY", font=pf, fill=(10, 14, 30))
    for size in range(220, 70, -10):
        f = b._font("Bold", size)
        if d.textlength(number, font=f) <= W - 160:
            break
    d.text((72, 190), number, font=f, fill=(255, 255, 255))
    lf = b._font("Medium", 44)
    for i, line in enumerate(b._wrap(d, label, lf, W - 160)[:3]):
        d.text((72, 190 + int(size * 1.25) + i * 58), line, font=lf, fill=(205, 214, 240))
    d.line([(72, H - 96), (W - 72, H - 96)], fill=(70, 82, 120), width=2)
    d.text((72, H - 76), footer, font=b._font("Medium", 28), fill=(170, 182, 214))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def post_number(b, state, ds, now, now_min, dry) -> str:
    today = now.strftime("%Y-%m-%d")
    entries = [e for e in b.load_archive() if e.get("date") == today and e.get("kind") in ("news", "breaking", "tool")
               and e.get("summary")]
    if len(entries) < 2:
        return "wait" if now_min < 20 * 60 + 30 else "skip"
    lines = [f"[{i}] {_text(e)}" for i, e in enumerate(entries)]
    r = b.gemini_json(
        "Below are today's verified posts. Pick the single most striking NUMBER that appears in them (a size, "
        "speed, price, percentage or count) that makes sense on its own with a short label. Copy the number "
        "exactly as written in the post, including an attached unit such as '900-page', '81.5%' or '$20 billion'. "
        "The label (max 10 words) must be a COMPLETE, self-explanatory phrase, never cut off mid-thought, and may "
        "use only words from that post. Return JSON "
        '{"index": int, "number": "...", "label": "..."} or {"index": -1} if no number stands out.\n\n'
        + "\n".join(lines), 0.1)
    i, number, label = r.get("index"), str(r.get("number", "")).strip(), str(r.get("label", "")).strip()
    if not isinstance(i, int) or not 0 <= i < len(entries) or not number or not label or len(label) > 80 \
            or not re.search(r"\d", number) or len(number) > 14:
        return "skip"
    e = entries[i]
    src = _text(e)
    if number not in src or _grounded(b, label, src):
        b.log("  number of the day rejected:", number, label)
        return "skip"
    check = b.gemini_json(
        "You are a strict editor. Using ONLY the POST, decide whether this line reads as a complete, "
        "grammatical phrase that is not cut off and that accurately describes the number. "
        'Return JSON {"ok": bool}\n\n' + f"POST:\n{src}\n\nLINE: {number} - {label}", 0.0)
    if not check.get("ok"):
        b.log("  number of the day rejected by editor check:", number, label)
        return "skip"
    caption = "\n".join(["🔢 <b>Number of the day</b>", "", f"<b>{html.escape(number)}</b> · {html.escape(label)}", "",
                         f'The story: <b>{html.escape(e["headline"])}</b>', "", html.escape(e["summary"]), "",
                         f'🔗 <a href="{html.escape(e["url"], quote=True)}">{html.escape(e["source"])}</a>', "",
                         "#AI #NumberOfTheDay"])
    try:
        card = make_number_card(b, number, label, f'{e["source"]}  ·  {now.strftime("%d %b %Y")}')
    except Exception as ex:
        b.log("number card failed:", ex)
        card = None
    if dry:
        b.log("--- DRY RUN NUMBER OF THE DAY ---\n" + caption)
        return "dry"
    b.send_telegram(caption, e["url"], b.is_quiet(now_min), card, share_title="Number of the day")
    return "done"


def post_quiz(b, state, ds, now, now_min, dry) -> str:
    since = (now - timedelta(days=6)).strftime("%Y-%m-%d")
    entries = [e for e in b.load_archive() if e.get("date", "") >= since and e.get("kind") in ("news", "breaking", "paper")
               and e.get("summary") and e.get("key_detail")]
    if len(entries) < 4:
        return "skip"
    e = random.Random(now.strftime("%G-W%V") + "-quiz").choice(entries)
    src = _text(e)
    r = b.gemini_json(
        "Write ONE multiple-choice quiz question that can be answered from the POST below and nothing else. Four "
        "options, exactly one correct, the wrong ones plausible but clearly wrong according to the post. Use only "
        "names and numbers that appear in the post. Question max 200 characters, options max 80 characters each, "
        'explanation max 120 characters. Return JSON {"question": "...", "options": ["a","b","c","d"], '
        f'"correct": 0-3, "explanation": "..."}}\n\nPOST:\n{src}', 0.3)
    q, opts, ok = str(r.get("question", "")).strip(), r.get("options"), r.get("correct")
    expl = str(r.get("explanation", "")).strip()
    if not q or not isinstance(opts, list) or len(opts) != 4 or not isinstance(ok, int) or not 0 <= ok < 4 \
            or len({str(o).strip().lower() for o in opts}) != 4 or len(q) > 250 or not expl:
        return "skip"
    opts = [str(o).strip()[:100] for o in opts]
    probs = _grounded(b, " ".join([q, expl] + opts), src)
    if probs:
        b.log("  quiz rejected:", probs[:3])
        return "skip"
    verdict = b.gemini_json(
        "You are a strict fact-checker. Using ONLY the POST, is the option marked correct really correct, and "
        "is every other option wrong or unsupported by the post? Return JSON "
        '{"valid": bool}\n\n' + f"POST:\n{src}\n\nQUESTION: {q}\nOPTIONS: {opts}\nMARKED CORRECT: {opts[ok]}", 0.0)
    if not verdict.get("valid"):
        b.log("  quiz rejected by fact-checker")
        return "skip"
    if dry:
        b.log("--- DRY RUN QUIZ ---\n", q, opts, "correct:", opts[ok], "|", expl)
        return "dry"
    res = b.tg("sendPoll", chat_id=b.target_channel(), question="🧠 AI Quiz: " + q[:290], type="quiz",
               options=[{"text": o} for o in opts], correct_option_id=ok, explanation=expl[:200], is_anonymous=True,
               disable_notification=b.is_quiet(now_min))
    b.tg("sendMessage", chat_id=b.target_channel(), parse_mode="HTML", disable_notification=True,
         reply_to_message_id=res["result"]["message_id"], allow_sending_without_reply=True,
         text=f'📖 This quiz comes from: <a href="{html.escape(e["url"], quote=True)}">{html.escape(e["headline"])}</a>'
              f' ({html.escape(e["source"])})')
    return "done"


def post_spotlight(b, state, ds, now, now_min, dry) -> str:
    since = (now - timedelta(days=6)).strftime("%Y-%m-%d")
    by_co: dict = {}
    for day, v in sorted(state["days"].items()):
        if day < since:
            continue
        for p in v.get("posts", []):
            if p.get("company") and p.get("kind") in ("news", "breaking") and not p.get("retracted"):
                by_co.setdefault(p["company"], []).append(p)
    if not by_co:
        return "skip"
    company, posts = max(by_co.items(), key=lambda kv: (len(kv[1]), kv[0]))
    if len(posts) < 2:
        return "skip"
    rows = [f'{i}. {b.CATEGORIES.get(p.get("category"), "📰")} {html.escape(p["headline"])} · '
            f'<a href="{html.escape(p["url"], quote=True)}">{html.escape(p["source"])}</a>'
            for i, p in enumerate(posts[-6:], 1)]
    text = "\n".join([f"🏢 <b>Company spotlight: {html.escape(company)}</b>", "",
                      f"{len(posts)} stories about {html.escape(company)} on this channel this week:", ""] + rows
                     + ["", f"#AI #{re.sub(r'[^A-Za-z0-9]', '', company)}"])
    if dry:
        b.log("--- DRY RUN SPOTLIGHT ---\n" + text)
        return "dry"
    b.send_telegram(text, "", b.is_quiet(now_min), share_title=f"Company spotlight: {company}")
    return "done"


RUNNERS = {"number": post_number, "quiz": post_quiz, "spotlight": post_spotlight}


def run_due(b, state, ds, now, now_min, dry) -> bool:
    """Runs at most one due extra. Returns True if something was posted (or would be, in a dry run)."""
    done = ds.setdefault("extras", [])
    for name, weekdays, t in SCHEDULE:
        if name in done or (weekdays is not None and now.weekday() not in weekdays) or now_min < t:
            continue
        if now_min > t + WINDOW_MIN:
            done.append(name)                         # missed its window today
            continue
        result = RUNNERS[name](b, state, ds, now, now_min, dry)
        b.log(f"extra '{name}': {result}")
        if result == "wait":
            continue
        if not dry:
            done.append(name)
        return result in ("done", "dry")
    return False
