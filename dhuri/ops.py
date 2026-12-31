"""One run = pick today's topic, write, render, check, post. Nothing waits for a person."""
import os
import re
import shutil
import tempfile
from collections import Counter
from datetime import timedelta
from hashlib import sha1
from pathlib import Path

from . import discover, quality, render, stories, voice, writer
from .core import DATA, OUT, HttpError, config, iso, load, now, parse_dt, redact, save
from .meta import Meta, TokenExpired


def slot_now(at=None):
    return "morning" if 5 <= (at or now()).hour < 15 else "evening"     # GitHub can run the evening job after midnight


def too_soon(posts, hist):
    """Why a breaking reel may not go out right now, or None."""
    cfg, at = config("settings"), now()
    last = max((p["created"] for p in posts if p.get("status") in ("published", "partial")), default="")
    if last > iso(at - timedelta(minutes=cfg["breaking"]["min_gap_minutes"])):
        return "the last reel went out too recently"
    if sum(1 for h in hist if h.get("kind") == "news" and h["created"][:10] == at.date().isoformat()) >= cfg["max_news_per_day"]:
        return "today's news limit is reached"
    return None


def pending(run):
    """Cheap check before the heavy video machine is set up: is there breaking news to post?"""
    discover.discover(run)
    why = too_soon(load("posts.json", []), load("history.json", []))
    found = 0 if why else len(stories.ranked(load("discoveries.json", []), breaking=True))
    run.note(why or f"{found} new Dhuri stories")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"found={'true' if found else 'false'}\n")


def slot_day(at=None):
    """The day a run belongs to: before 5 AM it is still finishing the previous evening."""
    return ((at or now()) - timedelta(hours=5)).date().isoformat()


def full_caption(script, ref):
    b = config("settings")["brand"]
    return (f"{script['caption']}\n\nDhuri, Punjab\nRoz subah aur shaam Dhuri ki baatein: follow @{b['handle']}\n\n"
            f"{' '.join(writer.tags(script))}\n\n{ref}")


# ---------------------------------------------------------------- choosing
def window_open(topic, at=None):
    w = topic.get("window")
    if not w:
        return False
    md = (at or now()).strftime("%m-%d")
    a, b = w
    return a <= md <= b if a <= b else (md >= a or md <= b)   # a window may wrap the new year


def pick_topic(hist, at=None):
    """Topics in turn: the pillar posted longest ago goes first; a topic whose season is on goes before everything."""
    at = at or now()
    cfg = config("settings")
    pillars = list(config("pillars")["pillars"])
    topics = config("facts")["topics"]
    last = {t["id"]: max((h["created"] for h in hist if h.get("topic") == t["id"]), default="") for t in topics}
    cool = iso(at - timedelta(days=cfg["repeat_topic_after_days"]))
    free = [t for t in topics if not last[t["id"]] or last[t["id"]] < cool]
    if not free:
        free = sorted(topics, key=lambda t: last[t["id"]])[:5]
    seasonal = [t for t in free if window_open(t, at) and not last[t["id"]] > iso(at - timedelta(days=4))]
    if seasonal:
        return sorted(seasonal, key=lambda t: last[t["id"]])[0]
    seasonless = [t for t in free if not t.get("window") or window_open(t, at)]
    when = {p: max((h["created"] for h in hist if h.get("pillar") == p), default="") for p in pillars}
    recent = sorted(hist, key=lambda h: h["created"])[-3:]
    art_used = {t.get("art") for t in topics if t["id"] in {h.get("topic") for h in recent}}
    day = at.strftime("%Y%m%d")   # same order all day, a different one tomorrow, so the file order never decides

    def shuffle(t):
        return (last[t["id"]], t.get("art") in art_used, sha1(f"{day}{t['id']}".encode()).hexdigest())
    for p in sorted(pillars, key=lambda p: when[p]):
        mine = sorted((t for t in seasonless if t["pillar"] == p), key=shuffle)
        if mine:
            return mine[0]
    return None


def candidates(hist, at=None):
    """Every topic in the order they should be tried."""
    out, hist2 = [], list(hist)
    for _ in range(len(config("facts")["topics"])):
        t = pick_topic(hist2, at)
        if not t or t in out:
            break
        out.append(t)
        hist2.append({"topic": t["id"], "pillar": t["pillar"], "created": iso()})
    return out


def choose(run, hist, force_topic=None, breaking=False):
    """Hot news first, then the next topic in turn. Returns a script that passed every script check."""
    cfg, today = config("settings"), now().date().isoformat()
    news_today = sum(1 for h in hist if h.get("kind") == "news" and h["created"][:10] == today)
    if not force_topic and news_today < cfg["max_news_per_day"] and stories.available():
        try:
            s = stories.daily_news(run, breaking)
            if s and not writer.check(s):
                return s
        except Exception as e:
            run.error(f"news writer: {type(e).__name__}: {e}")
    if breaking:    # breaking runs post news or nothing
        return None
    topics = [t for t in config("facts")["topics"] if t["id"] == force_topic] if force_topic else candidates(hist)
    if cfg.get("news_only") and not force_topic:   # sirf taaza khabar; khabar na ho to sirf wahi topic jiska season abhi chal raha hai
        topics = [t for t in topics if t.get("window") and window_open(t, now())]
    for t in topics:
        repeats = sum(1 for h in hist if h.get("topic") == t["id"])
        s = None
        if stories.available() and (repeats or not writer.scripted(t)):
            angle = ("\nThis topic was covered before. Use a fresh angle (a quiz, a myth versus fact, or a surprising comparison) and a new hook.\n" if repeats else "")
            try:
                s = stories.from_topic(t, run, angle)
            except Exception as e:
                run.note(f"model draft failed for {t['id']}: {type(e).__name__}: {e}")
        if s is None and not repeats:
            s = writer.scripted(t)
        elif s is None and not stories.available():
            s = writer.scripted(t)    # no model today: a repeat with the hand-written words beats posting nothing
            if s:
                s = {**s, "id": f"{s['id']}-r{repeats}"}
        if s is None:
            continue
        s.setdefault("id", f"topic-{t['id']}")
        if repeats and not s["id"].endswith(f"-r{repeats}"):
            s["id"] += f"-r{repeats}"
        problems = writer.check(s)
        if problems:
            run.note(f"rejected {s['id']}: {'; '.join(problems)}")
            continue
        return s
    return spare(hist)     # the day's reel must not be missed


def spare(hist, avoid=None):
    """A hand-written story told again, the longest-unused first."""
    told = {t["id"]: [h["created"] for h in hist if h.get("topic") == t["id"]] for t in config("facts")["topics"]}
    for t in sorted(config("facts")["topics"], key=lambda t: max(told[t["id"]], default="")):
        s = None if t["id"] == avoid or t.get("window") and not window_open(t) else writer.scripted(t)
        if s and not writer.check(s):
            return {**s, "id": f"{s['id']}-r{len(told[t['id']])}"}
    return None


# ---------------------------------------------------------------- making
def make(script, run, folder=None):
    """Script to finished files. Raises if any quality gate fails."""
    folder = Path(folder or OUT)
    folder.mkdir(parents=True, exist_ok=True)
    problems = writer.check(script)
    if problems:
        raise RuntimeError(f"script rejected: {'; '.join(problems)}")
    cfg, sid = config("settings"), script["id"]
    speech, timing, engine = voice.narrate(script["lines"], cfg["voice"])
    total = timing[-1][1] + .12 + render.OUTRO
    seed = int(sha1(sid.encode()).hexdigest()[:6], 16)
    wav, mp4 = folder / f"{sid}.wav", folder / f"{sid}.mp4"
    voice.mix(speech, total, wav, seed, music_gain=.04 if script.get("serious") else .11, cuts=[a - .12 for a, _ in timing[1:]] + [timing[-1][1] + .12])
    cues, _ = render.video(script, timing, wav, mp4, speech=speech)
    bad = quality.check_video(mp4, script, cues, timing, total)
    if bad:
        mp4.rename(folder / f"{sid}.rejected.mp4")
        raise RuntimeError(f"video rejected: {'; '.join(bad)}")
    wav.unlink()
    render.srt(cues, folder / f"{sid}.srt")
    render.cover(script, folder / f"{sid}-cover.jpg")
    run.note(f"{sid}: {total:.1f}s reel, voice {engine}, passed every video check")
    return {"video": mp4.name, "cover": f"{sid}-cover.jpg", "subtitles": f"{sid}.srt", "seconds": round(total, 1), "voice": engine, "sha256": quality.sha(mp4)}


# ---------------------------------------------------------------- the daily run
def run_slot(run, slot="auto", dry=False, force=False, topic=None, meta=None, media_dir=None, skip_discover=False):
    cfg = config("settings")
    slot = slot_now() if slot == "auto" else slot
    today = slot_day()
    hist, posts = load("history.json", []), load("posts.json", [])
    done = ("published", "partial", "dry_run") if dry else ("published", "partial")   # a test run never blocks the real post
    breaking = slot == "breaking"
    if breaking and not force and (why := too_soon(posts, hist)):
        return run.skip(why)
    if not breaking and not force and any(p["date"] == today and p["slot"] == slot and p.get("status") in done for p in posts):
        return run.skip(f"the {slot} reel for {today} is already done")
    if not cfg["publishing_enabled"] and not dry:
        run.note("publishing_enabled is false: the reel is made but not posted")
        dry = True
    meta = meta or Meta()
    if not dry and meta.missing():
        return run.skip(f"Meta secrets are not set: {', '.join(meta.missing())}")
    if not dry:
        page, user = meta.check_accounts()    # wrong account = stop before anything is made
        run.note(f"connected to @{user}" + (f" and {page}" if page else ""))
    if not skip_discover:
        try:
            discover.discover(run)
        except Exception as e:
            run.error(f"discover: {e}")
    script = choose(run, hist, topic, breaking)
    if not script:
        if breaking:
            return run.skip("no new Dhuri story passed the checks")
        run.error("no script passed the checks")
        return
    try:
        media = make(script, run, media_dir)
    except Exception as e:      # one bad script (text too long, voice trouble) must not cost the day its reel
        backup = None if breaking else spare(hist, script.get("topic"))
        if not backup:
            raise
        run.note(f"{script['id']} could not be made ({type(e).__name__}: {str(e)[:160]}); using {backup['id']} instead")
        script = backup
        media = make(script, run, media_dir)
    ref = "D24-" + sha1(script["id"].encode()).hexdigest()[:6].upper()
    rec = {"id": script["id"], "ref": ref, "slot": slot, "date": today, "kind": script["kind"], "topic": script.get("topic"), "pillar": script["pillar"],
           "title": script["title"], "created": iso(), "sha256": media["sha256"], "seconds": media["seconds"], "status": "rendered", "platforms": {}}
    run.r["processed"] += 1
    if dry:
        rec["status"] = "dry_run"
    else:
        publish(run, meta, rec, script, Path(media_dir or OUT) / media["video"])
    if rec["status"] in ("published", "partial"):   # what went out is never posted again; test runs use nothing up
        save("history.json", hist + [{k: rec[k] for k in ("id", "title", "pillar", "kind", "topic", "sha256", "created")}])
    save("posts.json", (posts + [rec])[-400:])
    if rec["status"] == "partial":
        raise RuntimeError("the reel went out on some platforms but not all; see data/posts.json")


def publish(run, meta, rec, script, video):
    cap = full_caption(script, rec["ref"])
    loc = meta.find_location()
    save_rec = lambda: None
    targets = [("instagram", lambda st: meta.ig_reel(video, cap, rec["ref"], st, save_rec, location_id=loc))]
    if meta.fb_enabled:
        targets.append(("facebook", lambda st: meta.fb_reel(video, cap, rec["ref"], st, save_rec)))
    for name, send in targets:
        st = rec["platforms"].setdefault(name, {})
        try:
            r = send(st)
            st.update(id=r["id"], permalink=r.get("permalink"), published_at=iso())
            run.r["published"] += 1
            run.note(f"{name}: confirmed {st['permalink']}")
        except TokenExpired:
            raise
        except Exception as e:
            st["error"] = redact(e)
            run.error(f"{name}: {e}")
    done = [bool(rec["platforms"][n].get("id")) for n, _ in targets]
    rec["status"] = "published" if all(done) else "partial" if any(done) else "failed"
    if config("settings")["post_story"] and rec["platforms"].get("instagram", {}).get("id"):
        try:
            rec["platforms"]["instagram"]["story"] = meta.ig_story(video)
            run.note("instagram story posted")
        except Exception as e:
            run.error(f"instagram story: {e}")
    if config("settings")["post_story"] and meta.fb_enabled and rec["platforms"].get("facebook", {}).get("id"):
        try:
            rec["platforms"]["facebook"]["story"] = meta.fb_story(video)
        except Exception as e:
            run.error(f"facebook story: {e}")
    if rec["status"] == "failed":
        raise RuntimeError("the reel could not be posted anywhere")


def repost_instagram(run, folder, meta=None):
    """Put a reel that reached Facebook but not Instagram onto Instagram, with the same words."""
    meta, posts = meta or Meta(), load("posts.json", [])
    rec = next((p for p in reversed(posts) if p.get("status") == "partial" and not p["platforms"].get("instagram", {}).get("id")), None)
    if not rec:
        return run.skip("no reel is waiting for Instagram")
    if meta.missing():
        return run.error(f"missing: {', '.join(meta.missing())}")
    meta.check_accounts()
    video = next(Path(folder).rglob(f"{rec['id']}.mp4"), None)
    on_facebook = meta.fb_find(rec["ref"])     # its description is the full caption
    if not video or not on_facebook:
        return run.error(f"cannot repost {rec['id']}: the video file or the Facebook post was not found")
    st = rec["platforms"]["instagram"] = {}
    r = meta.ig_reel(video, on_facebook["description"], rec["ref"], st, lambda: None, location_id=meta.find_location())
    st.update(id=r["id"], permalink=r.get("permalink"), published_at=iso())
    rec["status"] = "published"
    run.r["processed"] = run.r["published"] = 1
    run.note(f"instagram: confirmed {st['permalink']}")
    save("posts.json", posts)
    if config("settings")["post_story"]:
        try:
            st["story"] = meta.ig_story(video)
            save("posts.json", posts)
        except Exception as e:
            run.note(f"instagram story: {e}")


# ---------------------------------------------------------------- numbers and health
def analytics(run, meta=None):
    meta, posts = meta or Meta(), load("posts.json", [])
    perf = load("performance.json", {"posts": {}, "followers": {}})
    if meta.missing():
        run.note(f"no platform numbers: {', '.join(meta.missing())} not set")
    else:
        perf["followers"][iso()[:10]] = meta.followers()
        for p in posts[-30:]:
            ig = p.get("platforms", {}).get("instagram", {}).get("id")
            if ig:
                perf["posts"][p["id"]] = {**meta.ig_metrics(ig), "updated": iso()}
                run.r["processed"] += 1
    save("performance.json", perf)
    rows = []
    for p in posts:
        m = perf["posts"].get(p["id"], {})
        if m.get("views"):
            rows.append({**p, "views": m["views"], "useful": 100 * (m.get("saved", 0) + m.get("shares", 0)) / m["views"]})
    out = ["# Performance report", f"Updated {iso()[:16].replace('T', ' ')} IST. {len(rows)} reels with numbers.", ""]
    if len(rows) < 6:
        out.append("Abhi comparison ke liye kam reels hain. 6 reels ke baad pillar aur slot ka comparison dikhega.")
    else:
        for title, key in (("Topic", "pillar"), ("Slot", "slot"), ("Kind", "kind")):
            g = {}
            for r in rows:
                g.setdefault(r[key], []).append(r)
            out += [f"## {title}", "| | Posts | Avg views | Saves + shares per 100 views |", "|---|---|---|---|"]
            for k, v in sorted(g.items(), key=lambda kv: -sum(x["useful"] for x in kv[1]) / len(kv[1])):
                out.append(f"| {k} | {len(v)} | {sum(x['views'] for x in v) / len(v):.0f} | {sum(x['useful'] for x in v) / len(v):.2f} |")
            out.append("")
    out += ["", "## Posts", *[f"- {p['date']} {p['slot']}: {p['title']} ({p['status']})" for p in posts[-14:]]]
    (DATA / "report.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    run.note(f"report written, {len(rows)} reels with numbers")


def maintain(run, meta=None):
    """Weekly health check. Anything needing a person is written to data/maintenance.md."""
    todo, meta = [], meta or Meta()
    if meta.missing():
        todo.append(f"Meta is not connected. Missing secrets: {', '.join(meta.missing())}")
    else:
        try:
            t = meta.token_info()
        except HttpError as e:      # Meta only shows token details to the app's own developers
            run.note(f"token expiry could not be read: {str(e)[:120]}")
        else:
            if not t["valid"]:
                todo.append("The Meta token is not valid. Create a new one.")
            elif t["days_left"] is not None and t["days_left"] < 14:
                todo.append(f"The Meta token expires in {t['days_left']} days.")
            if t["missing_scopes"]:
                todo.append(f"The Meta token lacks: {', '.join(t['missing_scopes'])}")
        meta.check_accounts()
    week = iso(now() - timedelta(days=7))
    runs = [r for r in load("runs.json", []) if r["started"] > week]
    todo += [f"{k}: {v} run(s) with errors this week" for k, v in Counter(r["workflow"] for r in runs if r["status"] in ("failed", "completed_with_errors")).items()]
    dead = [k for k, v in load("feed-health.json", {}).items() if not v["ok"]]
    if dead:
        todo.append(f"Feeds not readable at the last check: {', '.join(dead)}")
    got = sum(1 for p in load("posts.json", []) if p["date"] >= week[:10] and p["status"] == "published")
    if got < 10:
        todo.append(f"Only {got} reels went out in the last 7 days; the plan is 14.")
    body = f"{len(runs)} runs this week, {got} reels posted.\n\n" + ("\n".join(f"- [ ] {t}" for t in todo) or "Nothing needs attention.")
    (DATA / "maintenance.md").write_text(f"# Weekly check, {iso()[:10]}\n\n{body}\n", encoding="utf-8")
    run.r["processed"] = len(runs) or 1
    for t in todo:
        run.error(t)
