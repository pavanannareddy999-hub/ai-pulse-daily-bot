# AI news Telegram bot

Public archive site + RSS, trust badges, share buttons, diversity guard, and an automated test suite are included (see sections below).

6-7 posts a day at random times (IST): verified AI news, a "paper in plain words" and a "tool of the day", plus breaking news, a ~10pm recap and a Sunday weekly roundup with a poll. Gemini writes, GitHub Actions runs it.

## How accuracy is enforced
1. Allowlist only: AI labs' own sites (OpenAI, Google, Google Research, DeepMind, Anthropic, Meta, Microsoft, NVIDIA, AWS, Hugging Face, Mistral, Cohere, Stability) and reputable press (TechCrunch, The Verge, MIT Tech Review, Ars Technica, Wired, IEEE Spectrum, SiliconANGLE, Engadget, VentureBeat, Reuters, Nature, Science, plus Inc42, Mint, Economic Times, The Hindu for India). Reddit/X/random sites are never a source. Hacker News is only a popularity signal and its links must be allowlisted.
2. Press stories need a second independent publisher ("Also reported by"). Lab claims are attributed ("OpenAI says...").
3. The bot downloads the full article (or paper abstract); Gemini may use ONLY that text.
4. Hard checks: every cited quote must appear word-for-word in the source; every number and name in the post must appear in it.
5. A second Gemini call is a strict fact-checker. Any failure = story rejected, next one tried; if none pass, nothing is posted.
6. "Tool of the day" uses only GitHub's own data (no generated claims) and filters for licence, stars, non-fork, English description.
Limit: this proves a post matches its source, not that the source is right - hence trusted publishers only.

## What it posts
| Lane | When | Notes |
|---|---|---|
| News | 6-7 random times/day, 8 windows 07:30-21:30 | category tag, image card, source link in text + button, date, corroboration link |
| Paper in plain words | Mon/Wed/Fri/Sun, replaces one news slot | from Hugging Face Daily Papers (arXiv fallback), written from the abstract, attributed to the authors |
| Tool of the day | Tue/Thu/Sat, replaces one news slot | new GitHub AI repos, template post, "review before running" warning |
| Breaking | within ~30 min, max 2/day, outside the schedule | major releases from OpenAI, Google, DeepMind, Anthropic, Meta, Mistral only; same verification |
| Today in AI | ~22:00 daily | recap of the day's verified posts; also mirrored to email/webhook if configured |
| Week in AI + poll | Sunday ~20:00 | top 7 stories + anonymous poll "Which story mattered most?" |
| Bot report (DM to you) | Monday ~09:00 | posts, rejections by reason, fallback usage, dead sources |
If a paper/tool slot has nothing suitable it falls back to news. Posts after 21:00 are silent. Failed stories are never retried.

### Trust badge on every post
| Badge | Meaning |
|---|---|
| 🏢 Company announcement · claims are the company's own | from a lab's own site; attributed, not independently verified |
| 📰 Reported by 2 independent outlets | press story confirmed by a second publisher |
| 📄 arXiv preprint · authors' own claims, peer review not confirmed | paper lane |
| 🧰 Open-source project · stats from GitHub | tool lane |

### Share button and growth
Posts in a public channel get a "📤 Share" button next to "Read the source" (it links to the post itself, so it needs a public @username channel; private/staging channels skip it). The Sunday roundup ends with an invite line.

### Diversity guard
Scheduled news posts are limited to 3 per company per day (variable `MAX_PER_COMPANY`, default 3). Breaking news is exempt.

## Setup (10 min)
1. Telegram: @BotFather -> /newbot -> copy token.
2. Create the channel (type Channel, public). Only admins can post by default - keep it that way: do NOT link a discussion group and add no other admins. Add your bot as admin with: Post messages, Edit messages, Delete messages, Change channel info, Pin messages.
3. Create a second PRIVATE channel for staging; add the bot there too.
4. Alerts: send /start to your bot in a private chat, open `https://api.telegram.org/bot<TOKEN>/getUpdates`, copy `chat.id`.
5. Gemini key: https://aistudio.google.com/apikey
6. Push this folder to a new GitHub repo (public = unlimited free Actions minutes; private repos get 2,000 min/month, which the 30-minute schedule fits).
7. Repo -> Settings -> Secrets and variables -> Actions:
   - Secrets: TELEGRAM_BOT_TOKEN, TELEGRAM_CHANNEL (@yourchannel), TELEGRAM_CHANNEL_STAGING, ALERT_CHAT_ID, GEMINI_API_KEY
   - Variables: POST_TARGET = staging (switch to live after a week of review)
   - Optional variables: SITE_URL (your GitHub Pages address), MAX_PER_COMPANY (default 3), TWO_SOURCE_RULE (claims or all), PHOTOS (on or off), CHANNEL_NAME (shown on image cards, default "AI Pulse Daily"), CHANNEL_HANDLE (@handle footer), CONTACT_HANDLE (welcome post), GEMINI_MODEL, GEMINI_FALLBACK_MODELS, EXTRA_FEEDS ("Name|feedurl, ...")
   - Optional secrets: BUTTONDOWN_API_KEY (email newsletter, creates a DRAFT; set variable NEWSLETTER_AUTOSEND=1 to send automatically), WEBHOOK_URL (Zapier/Make/IFTTT: receives the daily recap as JSON so you can cross-post to X, Instagram, etc.)
8. Actions -> "AI news poster" -> Run workflow, in this order:
   - mode test_alert -> you get a DM.
   - mode force_post + dry_run -> preview in the log; the card image is attached to the run as "card-preview".
   - mode force_post (no dry run) -> real post to staging, with the evidence quotes as a reply. Try force_paper and force_tool too.
   - mode setup_channel -> description + pinned welcome (run once with POST_TARGET=live).
9. Review staging for ~a week, then set POST_TARGET = live.

## Public archive website (GitHub Pages)
Every live post is also saved to `docs/posts.json` and the bot rebuilds a static site in `docs/`:
searchable and filterable by category, month archive pages, RSS feed (`feed.xml`), sitemap, and a public
corrections page. Staging posts are never published.
1. The repo must be **public** (free GitHub Pages needs it).
2. Repo -> Settings -> Pages -> Source: *Deploy from a branch* -> Branch: `main`, folder `/docs` -> Save.
3. Your site URL appears there (like `https://USER.github.io/REPO/`). Add it as repo variable `SITE_URL`, then run mode `rebuild_site` so the sitemap and RSS use it.
4. Put the site link in your Telegram channel description and pinned post.

## Fixing a mistake
Actions -> Run workflow:
- mode `retract`, target = the post's source URL (or `last`), note = optional reason -> deletes the Telegram post and replaces it on the website with a "Removed" entry on the corrections page.
- mode `correction`, target = URL (or `last`), note = text -> posts a "✏️ Correction" reply under it and shows the correction on the website.
Retracted posts are excluded from the recaps and never reposted. Mode `rebuild_site` regenerates the website without posting anything.

## How you find out when something fails
Set the `ALERT_CHAT_ID` secret (your own Telegram chat id) and run mode `test_alert` once to confirm you get messages.
The bot then DMs you a plain-English message with the cause and the fix, at most once per 6 hours per problem:
| Problem | What the alert says |
|---|---|
| Gemini quota / rate limit (429) | quota exceeded; it resets on its own, bot retries every 30 min |
| Gemini key invalid / expired / restricted | replace the `GEMINI_API_KEY` secret |
| Gemini model retired (404) | set repo variable `GEMINI_MODEL` |
| Telegram token rejected (401) | re-copy the token from @BotFather into `TELEGRAM_BOT_TOKEN` |
| Bot not admin / channel id wrong (403, chat not found) | add the bot as admin with "Post messages" |
| Nothing posted for 26h (any cause) | safety net: check the Actions log |
| Any other crash | generic alert with a link to the run |
Handled failures save state first, so nothing gets reposted. If the alert itself cannot be delivered (for example the Telegram token is dead), the run is marked failed so GitHub emails you; keep GitHub's "Actions" email notifications on.

## Tests
`pytest -q` runs 47 tests with no network (everything external is mocked): schedule, allowlist, fact checks, every lane, retract/correct, archive and site. GitHub runs them automatically on each push (`.github/workflows/tests.yml`). Run them locally after editing `bot.py`: `pip install -r requirements.txt -r requirements-dev.txt && pytest -q`.

## Notes
- Logo: add `assets/logo.png` (transparent, ~300px wide) and it appears on every card. Also set the channel photo in Telegram.
- Sites without RSS (Anthropic, Meta AI, Mistral, Cohere) are read from their news pages. The first scan only records a baseline, so nothing old is treated as new. These readers are best-effort; the Monday report tells you if one stops working.
- Breaking news is checked every 30 min, so it appears within ~30-60 min. Change the cron to `*/15` for faster (public repos only, for free minutes).
- Gemini free-tier limits: a typical day uses roughly 30-50 calls.
- Telegram's built-in channel stats (once you have enough subscribers) show which categories work.
- Some days will have fewer than 4 posts if not enough stories pass verification - by design.
- If GitHub ever pauses the schedule after long inactivity, re-enable it in the Actions tab (the stale alert will tell you).
- Edit PRIMARY_DOMAINS / PRESS_DOMAINS / WINDOWS / PAPER_WEEKDAYS / TOOL_WEEKDAYS in bot.py to tune.


## Source rule and photos
- `TWO_SOURCE_RULE` (default `claims`): a press story with no second outlet is still posted if it passes every accuracy check and its article has no rumour language (reportedly, leaked, unconfirmed, sources say). It carries the "Single-outlet report" badge. Company announcements are tried first, then press stories confirmed by two outlets, then single-outlet ones. Set `all` to require a second outlet for every press story (safest, fewer posts).
- Photos (`photos.py`, `PHOTOS=off` to disable): when an article names a physical product, device or robot, the bot searches Wikimedia Commons and replies to the post with up to 3 free-licensed photos (CC BY, CC BY-SA, CC0, public domain). A product name is used only if the article itself names it, logos, screenshots, portraits and similar files are skipped, and every photo is credited and labelled illustrative. It never copies images from news sites and never blocks a post if the search fails.

## Weekly "AI term explained"
Saturdays get one extra slot (`term`). The bot takes the next unused term from `TERMS` in `sources.py`, reads the introduction of its English Wikipedia article and writes a plain-words explainer from that text only. It passes the same quote, number and name checks and the Gemini fact-check as news, carries the "Explainer" badge and links to the Wikipedia article. Terms are never repeated; add more by editing `TERMS`. Test with the workflow mode `force_term`.

## Extras that keep the channel busy (extras.py)
All three use only posts the bot already published, and numbers and names are checked against that text.
- **Number of the day** (daily, from 18:30): one figure from today's posts on a branded card. Skipped if fewer than 2 posts that day or no figure checks out.
- **Friday quiz** (from 17:45): a one-question quiz poll built from one post of the last 7 days. The correct answer is set, the explanation shows after answering, and a reply names the source post. Options may only use names and numbers from that post, and a second Gemini pass must confirm the marked answer is the only correct one.
- **Company spotlight** (Sunday, from 18:45): the company with the most stories this week (at least 2), as a list of the headlines and links already posted. No AI-written text.
- **Cross-promotion**: the Sunday roundup ends with a line pointing to WarTech Daily. Change it with the variable `CROSSPROMO_LINE`, or set it to `off`.
- **Term explainer** now runs on Wednesdays and Saturdays.
- **Reactions**: turn them on in Telegram (channel > Manage > Reactions), no bot code needed.
Each extra runs at most once a day, within 3 hours of its time, and never blocks the news schedule.

## WhatsApp channel (whatsapp.py)
WhatsApp has no official API for posting to Channels, so the last step is manual. After a news post goes live, the bot also DMs you (`ALERT_CHAT_ID`) the image card with WhatsApp-formatted text. Tap the text to copy it, share the image to your WhatsApp channel and paste the text as its caption.
- Up to 3 a day: one news story each from the morning, afternoon and evening, and breaking news whenever it happens. Change the limit with the variable `WHATSAPP_PER_DAY` (`0` turns it off).
- No extra Gemini calls. Staging posts are not copied, and a failed copy never affects the Telegram post.
- `retract` and `correction` remind you to fix the WhatsApp channel when that post was copied to you.
- Mode `whatsapp_test` sends you the newest post in this format.
