"""Script rules shared by every kind of reel, and the hand-written fallback scripts.

A script is a dict: id, pillar, kind (topic or news), title, cover_title, caption, hashtags, lines, facts, sources.
Each line has say (Devanagari for the voice), text (Roman Hinglish for subtitles), head, art, action, optional chip.
"""
import re
from datetime import timedelta

from .core import config, iso, now, parse_dt
from .draw import PROPS

ACTIONS = {"talk", "walk", "point", "wave", "jump", "shrug", "think", "hold"}


def numbers(text):
    return {n.replace(",", "").rstrip(".") for n in re.findall(r"\d[\d,]*", str(text))}


def tags(script, limit=None):
    """Most specific tags first, then the brand tags; Instagram works best with five or fewer."""
    limit = limit or config("settings")["max_hashtags"]
    base = ["#Dhuri", "#Update24Dhuri"]
    own = [t for t in script.get("hashtags", []) if t not in base]
    return list(dict.fromkeys([*own[: limit - 2], *base]))[:limit]


def finish(s, facts, sources, expires=None):
    cfg = config("pillars")["pillars"][s["pillar"]]
    s.update(pillar_label=cfg["label"], facts=facts, sources=sources, expires_at=expires,
             verified_at=min(x["checked_at"] for x in sources))
    return s


def check(s, today=None):
    """Every reason this script may not go out. An empty list means it may."""
    bad, cfg = [], config("settings")
    ls = s.get("lines") or []
    if not 4 <= len(ls) <= 9:
        bad.append(f"{len(ls)} lines; expected 4 to 9")
    known = set().union(*(numbers(f) for f in s["facts"])) if s.get("facts") else set()
    shown = [s.get("cover_title", ""), s.get("caption", "")]
    for i, x in enumerate(ls, 1):
        for k in ("say", "text", "head", "art", "action"):
            if not x.get(k):
                bad.append(f"line {i}: missing {k}")
        if x.get("art") not in PROPS or x.get("action") not in ACTIONS:
            bad.append(f"line {i}: unknown art or action")
        if not re.search(r"[\u0900-\u097F]", x.get("say") or ""):
            bad.append(f"line {i}: narration must be in Devanagari")
        a, b = len((x.get("say") or "").split()), len((x.get("text") or "").split())
        if a and b and not .5 <= a / b <= 2:
            bad.append(f"line {i}: subtitle does not match narration")
        extra = numbers(x.get("say", "")) - numbers(x.get("text", ""))
        if extra - known:
            bad.append(f"line {i}: spoken number {sorted(extra - known)} is not a verified fact")
        shown += [x.get("text", ""), x.get("head", ""), x.get("chip") or ""]
    body = re.sub(r"(?m)^\d+\. ", "", "\n".join(shown))
    unknown = numbers(body) - known
    if unknown:
        bad.append(f"numbers without a source: {sorted(unknown)}")
    low = body.lower()
    bad += [f"banned phrase: {w}" for w in cfg["banned_phrases"] if w in low]
    if re.search(r"\b[6-9]\d{9}\b|[\w.]+@[\w.]+\.\w+", body):
        bad.append("contains a phone number or email address")
    if not s.get("sources"):
        bad.append("no source")
    ref = parse_dt(today) if today else now()
    if s.get("expires_at") and parse_dt(s["expires_at"]) < ref:
        bad.append("shelf life has passed")
    if s.get("verified_at") and parse_dt(s["verified_at"]) < ref - timedelta(days=cfg["max_fact_age_days"]):
        bad.append("facts need re-checking")
    return bad


def skip_reason(text):
    """Why a news item must not be turned into a reel, or [] if it may. No person reviews, so this is strict."""
    t = text.lower()
    return [k for k, ws in config("settings")["skip_news"].items() if any(re.search(rf"(?<!\w){re.escape(w)}s?(?!\w)", t) if w.isascii() else w in t for w in ws)]


def is_serious(text):
    """Crime, death, court and the like: allowed, but told soberly and only from a trusted publisher."""
    t = text.lower()
    return any(re.search(rf"(?<!\w){re.escape(w)}s?(?!\w)", t) if w.isascii() else w in t for w in config("settings")["serious_news"])


def scripted(topic):
    """The hand-written script for a topic, or None."""
    raw = (config("scripts")["scripts"] or {}).get(topic["id"])
    if not raw:
        return None
    s = {"id": f"topic-{topic['id']}", "pillar": topic["pillar"], "kind": "topic", "topic": topic["id"], "title": topic["title"],
         "cover_title": raw["cover_title"], "caption": raw["caption"].strip(), "hashtags": raw["hashtags"],
         "lines": [{**{k: v for k, v in x.items() if v not in ("", None)}, "mood": "wow" if i == 0 else "happy"} for i, x in enumerate(raw["lines"])]}
    return finish(s, [*topic["facts"], topic["title"]], [{**x, "checked_at": config("facts")["checked_at"]} for x in topic["sources"]])
