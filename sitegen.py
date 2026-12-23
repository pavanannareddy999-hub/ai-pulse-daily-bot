"""Static archive site for the channel (deployed with GitHub Pages from /docs).

Pure functions: build(out_dir, posts, cfg) writes
  index.html            latest posts, search + category filter (works without JS for the latest 60)
  archive/YYYY-MM.html  every post of a month (static, crawlable)
  corrections.html      public log of removed posts and corrections
  feed.xml              RSS 2.0 of the latest 50 posts
  posts.json            the whole archive (used by the search box)
  sitemap.xml, robots.txt   only when cfg["site_url"] is set
cfg keys: name, site_url, tg_link, colors {cat:(r,g,b)}, emojis {cat:emoji}
"""
import html
import json
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape as xesc

CSS = """
:root{--card:#121a2f;--line:#243050;--tx:#e8edf8;--mut:#9aa7c4;--lnk:#6ab3f3}
*{box-sizing:border-box}
body{margin:0;background:linear-gradient(#0a0e1c,#141f3d) fixed;color:var(--tx);
font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--lnk);text-decoration:none}a:hover{text-decoration:underline}
.wrap{max-width:760px;margin:0 auto;padding:22px 16px 70px}
h1{margin:6px 0 4px;font-size:30px}
.tag{color:var(--mut);margin:0 0 14px}
.btns a{display:inline-block;padding:8px 14px;border-radius:20px;background:#1d2a4a;margin:0 8px 8px 0;font-weight:600;font-size:14px;color:var(--tx)}
.btns a.pri{background:#2a7be4;color:#fff}
#q{width:100%;padding:12px 14px;border-radius:12px;border:1px solid var(--line);background:#0f1730;color:var(--tx);font-size:16px}
.chips{margin:10px 0 18px;display:flex;flex-wrap:wrap;gap:8px}
.chip{border:1px solid var(--line);background:transparent;color:var(--mut);border-radius:16px;padding:5px 12px;font-size:13px;cursor:pointer}
.chip.on{background:#2a7be4;border-color:#2a7be4;color:#fff}
.post{background:var(--card);border:1px solid var(--line);border-left:5px solid var(--ac,#888);border-radius:14px;padding:14px 16px;margin:0 0 14px}
.post .m{display:flex;gap:10px;align-items:center;flex-wrap:wrap;font-size:13px;color:var(--mut)}
.pill{display:inline-block;padding:2px 10px;border-radius:12px;font-weight:700;font-size:12px;color:#0a0e1c;background:var(--ac,#888)}
.post h2{font-size:19px;line-height:1.3;margin:8px 0 6px}
.post p{margin:6px 0}.kd{color:#d4dcf0}.bdg{font-size:13px;color:var(--mut)}
.corr{border-top:1px dashed var(--line);margin-top:8px;padding-top:6px;color:#ffd28a;font-size:14px}
footer{margin-top:28px;color:var(--mut);font-size:14px}
.empty{color:var(--mut);padding:20px 0}
"""

JS = """
const COL=%COLORS%, EMO=%EMOJIS%;
const $=s=>document.querySelector(s);
let all=null;
async function data(){
  if(!all){const r=await fetch('posts.json');all=(await r.json()).filter(p=>!p.removed).sort((a,b)=>b.ts-a.ts);}
  return all;
}
function el(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e;}
function safe(u){return /^https?:\\/\\//.test(u)?u:'#';}
function card(p){
  const a=el('article','post');a.id=p.id;a.style.setProperty('--ac','rgb('+(COL[p.category]||[136,146,176]).join(',')+')');
  const m=el('div','m');m.append(el('span','pill',(EMO[p.category]||'')+' '+p.category),el('span','',p.date+' '+p.time+' IST'));
  a.append(m,el('h2','',p.headline),el('p','',p.summary));
  if(p.key_detail)a.append(el('p','kd','\\u{1F4CC} '+p.key_detail));
  const s=el('p','');s.append('\\u{1F517} ');const l=el('a','',p.source);l.href=safe(p.url);l.rel='noopener nofollow';s.append(l);
  if(p.also){s.append(' \\u00B7 also: ');const l2=el('a','',p.also.source);l2.href=safe(p.also.url);l2.rel='noopener nofollow';s.append(l2);}
  a.append(s);if(p.badge)a.append(el('p','bdg',p.badge));
  (p.corrections||[]).forEach(c=>a.append(el('p','corr','\\u270F\\uFE0F Correction ('+c.date+'): '+c.note)));
  return a;
}
async function run(){
  const q=$('#q').value.trim().toLowerCase(), on=document.querySelector('.chip.on'), cat=on?on.dataset.cat:'';
  if(!q&&!cat){$('#latest').hidden=false;$('#results').hidden=true;return;}
  const rows=(await data()).filter(p=>(!cat||p.category===cat)&&(!q||(p.headline+' '+p.summary+' '+(p.key_detail||'')+' '+p.source).toLowerCase().includes(q))).slice(0,100);
  const box=$('#results');box.replaceChildren();
  if(!rows.length)box.append(el('p','empty','No posts match.'));
  rows.forEach(p=>box.append(card(p)));
  $('#latest').hidden=true;box.hidden=false;
}
$('#q').addEventListener('input',run);
document.querySelectorAll('.chip').forEach(c=>c.addEventListener('click',()=>{
  const was=c.classList.contains('on');document.querySelectorAll('.chip').forEach(x=>x.classList.remove('on'));
  if(!was)c.classList.add('on');run();}));
"""


# links to our other archive sites, shown at the bottom of every page
MORE_FROM_US = ('More from us: '
             '<a href="https://pavanannareddy999-hub.github.io/wartech-daily-bot/">🛡 WarTech Daily</a>'
             ' · '
             '<a href="https://pavanannareddy999-hub.github.io/cybersecurity-stories-bot/">🔐 Cyber Security Stories</a>')


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def _safe_url(u: str) -> str:
    return u if str(u).startswith(("http://", "https://")) else "#"


def post_html(p: dict, cfg: dict) -> str:
    r, g, b = cfg["colors"].get(p.get("category"), (136, 146, 176))
    emoji = cfg["emojis"].get(p.get("category"), "")
    also = ""
    if p.get("also"):
        a = p["also"]
        also = f' · also: <a href="{esc(_safe_url(a["url"]))}" rel="noopener nofollow">{esc(a["source"])}</a>'
    corr = "".join(f'<p class="corr">✏️ Correction ({esc(c["date"])}): {esc(c["note"])}</p>'
                   for c in p.get("corrections", []))
    kd = f'<p class="kd">📌 {esc(p["key_detail"])}</p>' if p.get("key_detail") else ""
    badge = f'<p class="bdg">{esc(p["badge"])}</p>' if p.get("badge") else ""
    tg = f' · <a href="{esc(_safe_url(p["tg"]))}">Telegram</a>' if p.get("tg") else ""
    return (f'<article class="post" id="{esc(p["id"])}" style="--ac:rgb({r},{g},{b})">'
            f'<div class="m"><span class="pill">{esc(emoji)} {esc(p.get("category", ""))}</span>'
            f'<span>{esc(p.get("date", ""))} {esc(p.get("time", ""))} IST</span></div>'
            f'<h2>{esc(p["headline"])}</h2><p>{esc(p.get("summary", ""))}</p>{kd}'
            f'<p>🔗 <a href="{esc(_safe_url(p["url"]))}" rel="noopener nofollow">{esc(p["source"])}</a>{also}{tg}</p>'
            f'{badge}{corr}</article>')


def page(title: str, desc: str, body: str, cfg: dict, canonical: str = "", rel: str = "") -> str:
    site = cfg.get("site_url", "")
    og = (f'<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}">'
          f'<meta property="og:type" content="website">')
    can = f'<link rel="canonical" href="{esc(canonical)}">' if canonical else ""
    feed = f'<link rel="alternate" type="application/rss+xml" title="{esc(cfg["name"])}" href="{rel}feed.xml">'
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)}</title>'
            f'<meta name="description" content="{esc(desc)}">{og}{can}{feed}'
            f'<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 viewBox=%270 0 64 64%27%3E'
            f'%3Crect width=%2764%27 height=%2764%27 rx=%2714%27 fill=%27%237c5cff%27/%3E%3Ctext x=%2732%27 y=%2744%27 '
            f'font-size=%2730%27 text-anchor=%27middle%27 fill=%27white%27 font-family=%27Arial%27 font-weight=%27700%27%3EAI%3C/text%3E%3C/svg%3E">'
            f'<style>{CSS}</style></head><body><div class="wrap">{body}'
            f'<footer><p>{MORE_FROM_US}</p></footer></div></body></html>')


def _header(cfg: dict, rel: str, n: int, updated: str) -> str:
    btns = []
    if cfg.get("tg_link"):
        btns.append(f'<a class="pri" href="{esc(cfg["tg_link"])}">Join on Telegram</a>')
    if cfg.get("wa_link"):
        btns.append(f'<a class="pri" href="{esc(cfg["wa_link"])}">Follow on WhatsApp</a>')
    btns += [f'<a href="{rel}feed.xml">RSS feed</a>', f'<a href="{rel}corrections.html">Corrections</a>']
    return (f'<header><h1>{esc(cfg["name"])}</h1>'
            f'<p class="tag">Verified AI news. Every post links to its original source. '
            f'{n} posts archived · updated {esc(updated)}</p><div class="btns">{"".join(btns)}</div></header>')


def build(out_dir, posts: list, cfg: dict) -> list:
    out = Path(out_dir)
    (out / "archive").mkdir(parents=True, exist_ok=True)
    written = []

    def write(rel: str, text: str):
        (out / rel).write_text(text, encoding="utf-8")
        written.append(rel)

    live = sorted([p for p in posts if not p.get("removed")], key=lambda p: p["ts"], reverse=True)
    site = cfg.get("site_url", "").rstrip("/")
    updated = datetime.now(timezone.utc).strftime("%d %b %Y %H:%M UTC")
    n_corr = sum(1 for p in posts if p.get("removed") or p.get("corrections"))
    write(".nojekyll", "")
    write("posts.json", json.dumps(posts, ensure_ascii=False, indent=0))

    # months
    months = sorted({p["date"][:7] for p in live}, reverse=True)
    for m in months:
        label = datetime.strptime(m, "%Y-%m").strftime("%B %Y")
        items = "".join(post_html(p, cfg) for p in live if p["date"].startswith(m))
        body = (f'<p><a href="../index.html">← {esc(cfg["name"])}</a></p><h1>{esc(label)}</h1>{items}')
        write(f"archive/{m}.html", page(f'{label} - {cfg["name"]}', f'AI news archive for {label}.', body, cfg,
                                         f"{site}/archive/{m}.html" if site else "", "../"))

    # index
    chips = "".join(f'<button class="chip" data-cat="{esc(c)}">{esc(cfg["emojis"].get(c, ""))} {esc(c)}</button>'
                    for c in cfg["emojis"] if c != "Other")
    latest = "".join(post_html(p, cfg) for p in live[:60]) or '<p class="empty">No posts yet. Check back soon.</p>'
    month_links = " · ".join(f'<a href="archive/{m}.html">{datetime.strptime(m, "%Y-%m").strftime("%b %Y")}</a>'
                             for m in months)
    js = JS.replace("%COLORS%", json.dumps({k: list(v) for k, v in cfg["colors"].items()})) \
           .replace("%EMOJIS%", json.dumps(cfg["emojis"]))
    body = (_header(cfg, "", len(live), updated) +
            '<input id="q" type="search" placeholder="Search all posts..." aria-label="Search posts">'
            f'<div class="chips">{chips}</div><div id="latest">{latest}</div><div id="results" hidden></div>'
            f'<footer><p>Older posts: {month_links or "none yet"}</p>'
            f'<p>Posts are written by AI from the original article and checked against it before publishing. '
            f'Company claims are attributed, not presented as proven. See the <a href="corrections.html">'
            f'corrections log</a> ({n_corr}).</p></footer><script>{js}</script>')
    write("index.html", page(f'{cfg["name"]} - verified AI news archive',
                             "Daily AI news, every post linked to its original source and fact-checked against it.",
                             body, cfg, f"{site}/" if site else ""))

    # corrections
    rows = []
    for p in sorted(posts, key=lambda p: p["ts"], reverse=True):
        if p.get("removed"):
            rows.append(f'<article class="post"><div class="m"><span>{esc(p.get("date", ""))}</span>'
                        f'<span class="pill">Removed</span></div><h2>{esc(p["headline"])}</h2>'
                        f'<p>Reason: {esc(p.get("reason") or "not given")}</p></article>')
        for c in p.get("corrections", []):
            rows.append(f'<article class="post"><div class="m"><span>{esc(c["date"])}</span>'
                        f'<span class="pill">Correction</span></div><h2>{esc(p["headline"])}</h2>'
                        f'<p>{esc(c["note"])}</p><p><a href="index.html#{esc(p["id"])}">View post</a></p></article>')
    body = (f'<p><a href="index.html">← {esc(cfg["name"])}</a></p><h1>Corrections and removals</h1>'
            f'<p class="tag">When we get something wrong, it is listed here.</p>'
            + ("".join(rows) or '<p class="empty">Nothing yet.</p>'))
    write("corrections.html", page(f'Corrections - {cfg["name"]}', "Corrections and removed posts.", body, cfg,
                                   f"{site}/corrections.html" if site else ""))

    # RSS
    items = []
    for p in live[:50]:
        pub = format_datetime(datetime.fromtimestamp(p["ts"], timezone.utc))
        desc = f'{p.get("summary", "")} {p.get("key_detail", "")} ({p.get("badge", "")})'.strip()
        items.append(f'<item><title>{xesc(p["headline"])}</title><link>{xesc(p["url"])}</link>'
                     f'<guid isPermaLink="false">{xesc(p["id"])}</guid><pubDate>{pub}</pubDate>'
                     f'<category>{xesc(p.get("category", ""))}</category>'
                     f'<description>{xesc(desc)}</description></item>')
    home = site or cfg.get("tg_link") or "https://t.me"
    write("feed.xml", '<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
          f'<title>{xesc(cfg["name"])}</title><link>{xesc(home)}</link>'
          '<description>Verified AI news, every item linked to its original source.</description>'
          f'<language>en</language>{"".join(items)}</channel></rss>')

    if site:
        urls = [f"{site}/", f"{site}/corrections.html"] + [f"{site}/archive/{m}.html" for m in months]
        write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
              + "".join(f"<url><loc>{xesc(u)}</loc></url>" for u in urls) + "</urlset>")
        write("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {site}/sitemap.xml\n")
    return written
