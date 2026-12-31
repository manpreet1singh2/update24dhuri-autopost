# Update24 Dhuri — roz 2 reels, apne aap

Instagram: **@update24dhuri**. Har roz subah (~8 AM IST) aur shaam (~7 PM IST) ek reel banti aur post hoti hai. Koi approval ya haath ka kaam nahi.

**Roz 2 reels (subah, shaam):** pehle Dhuri ki taaza/breaking khabar; khabar na ho to Dhuri ki achhi baatein (`config/facts.yml`).

## Kaise kaam karta hai
1. **Discover**: 12 RSS feeds (Google News / Bing News ke 7 Dhuri searches + HT, Indian Express, The Hindu, Amar Ujala, Loktej Punjab) padhta hai. Sirf Dhuri wali, taaza (3 din), bharose ke publishers ki khabrein bachti hain.
2. **Choose**: pehle hot, safe khabar (din me max 2). Nahi mili to topics baari-baari: *Old vs New, History, Facts, Culture* (aur mausam ke hisaab se Lohri/Vaisakhi jaise *Updates*). Ek topic 45 din se pehle repeat nahi hota.
3. **Write**: script sirf `config/facts.yml` ya khabar ke text se banti hai. Har number/naam source me hona zaroori hai (`dhuri/writer.py` + LLM fact-check). `OPENROUTER_API_KEY` na ho to 6 hath se likhi scripts (`config/scripts.yml`) chalti hain.
4. **Make**: cartoon host with lip sync (skia), Gemini voice (Kokoro fallback), word-highlight subtitles, music, cover. Video quality gates fail ho to post nahi hota.
5. **Post**: official Instagram Graph API se Reel + Story. Caption me hook, comment wala sawal, max 5 hashtags, AI-label.
Har vishay ki khabar chalti hai; sirf sexual violence, suicide, communal tanav aur sponsored **skip**. Crime/hadsa gambhir andaaz mein, bharose wale publisher se, bina aam logon ke naam.

## Ek baar ka setup
Poori guide: [docs/setup.md](docs/setup.md). Short me:
1. Is folder ko GitHub repo me push karo (branch `main`).
2. Settings → Secrets and variables → Actions me daalo: `META_ACCESS_TOKEN` (zaroori), `OPENROUTER_API_KEY` (recommended), optional `IG_USER_ID`, `FB_PAGE_ID`, `IG_LOCATION_ID`.
3. Actions tab → **Daily reels** → *Run workflow* → `dry_run` tick karke test karo, phir bina tick ke ek baar.
4. Uske baad schedule khud chalega.

## Commands
`python -m dhuri check-feeds` · `run --dry-run` · `run --slot morning|evening [--topic ID] [--force]` · `check-meta` · `analytics` · `maintain` · `pytest`

Folders: `config/` (feeds, topics, scripts, settings), `dhuri/` (code), `data/` (state, auto-commit hota hai), `out/` (videos, git me nahi).
Rendering ka tareeka [Chandigarh](https://github.com/manpreet1singh2/Chandigarh) pipeline se liya gaya hai, minimal line-art direction `doorlessai/stickman-video-director` se prerit.
