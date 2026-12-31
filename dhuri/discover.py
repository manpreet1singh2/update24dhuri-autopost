"""News leads from RSS. Only titles, snippets and links are kept; nothing is republished."""
import html
import re
import urllib.robotparser
from hashlib import sha1
from datetime import timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qs, urlparse

import feedparser

from .core import HttpError, config, http, iso, load, now, save, slug

_robots = {}
LATIN = re.compile(r"\bdhuri\b", re.I)


def allowed(url):
    """Respect robots.txt for article pages. An unreachable robots.txt counts as a no."""
    p = urlparse(url)
    if p.netloc not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            rp.parse(http("GET", f"{p.scheme}://{p.netloc}/robots.txt", retries=1, timeout=20, ok_json=False).text.splitlines())
        except HttpError as e:
            if e.status in (404, 410):
                rp.allow_all = True
            else:
                rp.disallow_all = True
        _robots[p.netloc] = rp
    return _robots[p.netloc].can_fetch("Update24Dhuri", url)


def fetch(url):
    if not allowed(url):
        raise HttpError(f"robots.txt does not allow {url}")
    return http("GET", url, retries=2, timeout=40, ok_json=False).text


def unwrap(link, google=True):
    """Bing and Google News give redirect links. Return the real article address when it can be found."""
    host = urlparse(link).netloc
    if "bing.com" in host:
        q = parse_qs(urlparse(link).query).get("url")
        return q[0] if q else link
    if host == "news.google.com" and google:   # slow, so only done for a story that is picked
        try:
            from googlenewsdecoder import gnewsdecoder
            r = gnewsdecoder(link, interval=1)
            if r.get("success") or r.get("status"):   # the key changed between decoder versions
                return r["decoded_url"]
        except Exception:  # decoder is optional; without it the lead still works from its snippet
            pass
    return link


def about_dhuri(text, scope):
    cfg = config("sources")
    t = text.lower()
    native = [w for w in cfg["dhuri_words"] if not w.isascii() and w in t]
    if not native and not LATIN.search(text):
        return False
    # "धुरी" is also the everyday Hindi word for an axis, so on its own it proves nothing
    unsure = native == ["धुरी"] or (LATIN.search(text) and scope != "punjab")
    if unsure and not any(c in t for c in cfg["punjab_context"]):
        return False
    return True


def about_region(text):
    """Punjab-wide useful news (schemes, exams, weather, festivals) that a Dhuri viewer would care about."""
    t = text.lower()
    return any(w in t for w in config("sources").get("region_words", []))


def lead_id(title, link):
    """A Punjabi or Hindi headline leaves few Latin letters, so two stories could share a slug: add a fingerprint."""
    if all(c.isascii() for c in title if c.isalpha()):
        return slug(title) or slug(link)
    return f"{slug(title)[:40]}-{sha1(title.encode()).hexdigest()[:10]}"


def published(e):
    for k in ("published", "updated"):
        if e.get(k):
            try:
                return iso(parsedate_to_datetime(e[k]))
            except (TypeError, ValueError):
                pass
    return None


def parse_feed(xml, feed):
    out = []
    for e in feedparser.parse(xml).entries:
        title = html.unescape(re.sub("<[^>]+>", "", e.get("title", ""))).strip()
        summary = html.unescape(re.sub(r"<[^>]+>", " ", e.get("summary", ""))).strip()
        publisher = ((e.get("source") or {}).get("title") or e.get("news_source") or "").strip()
        if " - " in title and not publisher:
            title, publisher = title.rsplit(" - ", 1)
        elif publisher and title.endswith(f" - {publisher}"):
            title = title[: -len(publisher) - 3]
        if not title or not e.get("link") or not (about_dhuri(f"{title} {summary}", feed["scope"]) or (feed["scope"] == "punjab" and about_region(f"{title} {summary}"))):
            continue
        out.append({"id": lead_id(title, e["link"]), "title": title, "summary": summary[:600], "source": publisher or feed["name"],
                    "source_url": unwrap(e["link"], google=False), "feed": feed["name"], "published": published(e) or iso(), "discovered_at": iso()})
    return out


def discover(run):
    """Read every feed. One broken feed never stops the rest."""
    leads = {x["title"]: x for x in load("discoveries.json", [])}
    health, cut = {}, iso(now() - timedelta(days=14))
    for feed in config("sources")["feeds"]:
        try:
            xml = http("GET", feed["url"], retries=2, timeout=40, ok_json=False).content
            found = parse_feed(xml, feed)
            health[feed["name"]] = {"ok": True, "dhuri_items": len(found), "checked": iso()}
            for x in found:
                leads.setdefault(x["title"], x)
        except Exception as e:
            health[feed["name"]] = {"ok": False, "error": str(e)[:160], "checked": iso()}
            run.error(f"feed {feed['name']}: {e}")
    fresh = sorted((x for x in leads.values() if x["published"] > cut), key=lambda x: x["published"], reverse=True)
    save("discoveries.json", fresh[:300])
    save("feed-health.json", health)
    ok = sum(h["ok"] for h in health.values())
    run.note(f"{ok} of {len(health)} feeds readable, {len(fresh)} Dhuri leads in the last 14 days")
    run.r["processed"] = ok
    if ok:   # a few dead feeds are normal; none alive is the only failure
        run.r["notes"] += [f"feed problem: {e}" for e in run.r["errors"]]
        run.r["errors"] = []
    return fresh
