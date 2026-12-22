"""Free-licensed illustrative photos from Wikimedia Commons for AI Drop news posts.

Safety rules (same idea as the WarTech Daily bot):
- Gemini may only suggest names of physical products, devices or robots that the article itself names.
- A query is used only if every word of it appears in the article.
- Only CC BY, CC BY-SA, CC0 and public-domain files whose title matches the query are kept.
- Logos, screenshots, portraits and similar files are skipped. Credits are always shown.
No photos are copied from news sites. Set PHOTOS=off to disable.
"""
import html
import os
import re
import time

import requests

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "AIDropBot/1.0 (https://t.me/aidrop_daily; https://github.com/pavanannareddy999-hub/ai-pulse-daily-bot)"}
MAX_IMAGES = 3
OK_LICENSE = re.compile(r"^(CC[ -]BY(-SA)?([ -]\d(\.\d)?)?|CC0.*|Public domain.*|PD.*)", re.I)
BAD_TITLE = re.compile(r"logo|icon|wordmark|signature|screenshot|portrait|headshot|diagram|flag|map\b|poster|"
                       r"cover|banner|crowd|protest|meme|stamp|coat of arms|chart|graph", re.I)
SENSITIVE = re.compile(r"casualt|wreck|crash|victim|dead|corpse|injur|attack|terror|nude|explicit", re.I)


def enabled() -> bool:
    return (os.getenv("PHOTOS") or "on").strip().lower() != "off"


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def strip_html(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def query_in_text(q: str, text: str) -> bool:
    """A query is allowed only if the article itself names it (all its words appear in the article)."""
    qt = norm(q).split()
    return bool(qt) and all(t in set(norm(text).split()) for t in qt)


def parse_commons(data: dict, query: str, limit: int) -> list[dict]:
    pages = (data.get("query") or {}).get("pages") or {}
    qt = norm(query).split()
    need = max(1, -(-len(qt) * 5 // 10))            # at least half of the query words must be in the file title
    out = []
    for p in sorted(pages.values(), key=lambda p: p.get("index", 999)):
        info = (p.get("imageinfo") or [{}])[0]
        title = p.get("title", "")
        meta = info.get("extmetadata") or {}
        lic = (meta.get("LicenseShortName") or {}).get("value", "")
        if not info.get("thumburl") or not OK_LICENSE.match(lic):
            continue
        if info.get("mime") not in ("image/jpeg", "image/png") or info.get("width", 0) < 600:
            continue
        if (meta.get("Restrictions") or {}).get("value") or BAD_TITLE.search(title):
            continue
        blob = f"{title} {strip_html((meta.get('ImageDescription') or {}).get('value', ''))} " \
               f"{(meta.get('Categories') or {}).get('value', '')}"
        if SENSITIVE.search(blob):
            continue
        tt = set(norm(title).split())
        if sum(1 for t in qt if t in tt) < need:
            continue
        artist = strip_html((meta.get("Artist") or {}).get("value", ""))[:40] or "Unknown"
        out.append({"url": info["thumburl"], "page": info.get("descriptionurl", ""), "artist": artist,
                    "license": lic})
    return out[:limit]


def is_busy(r) -> bool:
    """Wikimedia says 'slow down': HTTP 429/503, or a 200 reply whose JSON holds a busy error."""
    if r.status_code in (429, 503):
        return True
    try:
        code = (r.json().get("error") or {}).get("code", "")
    except ValueError:
        return False
    return "too-busy" in code or code in ("ratelimited", "maxlag")


def commons_get(params: dict) -> dict:
    """Up to 3 tries with short waits (kept short: the post is already out and the run still has to save it)."""
    for wait in (5, 10, None):
        r = requests.get(COMMONS_API, headers=UA, timeout=20, params=params)
        if not is_busy(r):
            r.raise_for_status()
            return r.json()
        if wait:
            time.sleep(wait)
    raise RuntimeError("Wikimedia Commons is busy, gave up after 3 tries")


def commons_search(queries: list[str]) -> list[dict]:
    imgs, seen = [], set()
    for q in queries:
        try:
            data = commons_get({
                "action": "query", "generator": "search", "gsrsearch": q + " filetype:bitmap",
                "gsrnamespace": 6, "gsrlimit": 12, "prop": "imageinfo",
                "iiprop": "url|mime|size|extmetadata", "iiurlwidth": 1280, "format": "json"})
            found = parse_commons(data, q, 2)
        except Exception as e:
            print(f"[photos] search failed for '{q}': {e}")
            continue
        for im in found:
            if im["url"] not in seen:
                seen.add(im["url"])
                imgs.append(im)
        if len(imgs) >= MAX_IMAGES:
            break
    return imgs[:MAX_IMAGES]


def find_images(pick: dict, article: str) -> list[dict]:
    if not enabled():
        return []
    raw = [q for q in (pick.get("image_queries") or [])[:3] if isinstance(q, str) and len(q) >= 3]
    qs = [q for q in raw if query_in_text(q, article)]
    return commons_search(qs) if qs else []


def caption(imgs: list[dict]) -> str:
    esc = html.escape
    parts = [f'<a href="{esc(i["page"], quote=True)}">{esc(i["artist"])}</a> ({esc(i["license"])})' for i in imgs]
    return "📷 Illustrative photos from Wikimedia Commons, not from the article: " + "; ".join(parts)
