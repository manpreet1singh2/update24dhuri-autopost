from datetime import datetime

import pytest

from dhuri import discover, ops, stories, writer
from dhuri.core import IST, config


def test_every_fact_topic_is_complete():
    pillars = set(config("pillars")["pillars"])
    for t in config("facts")["topics"]:
        assert t["pillar"] in pillars and t["facts"] and t["sources"], t["id"]


def test_handwritten_scripts_pass_checks():
    ok = 0
    for t in config("facts")["topics"]:
        s = writer.scripted(t)
        if s:
            assert writer.check(s) == [], t["id"]
            assert len(writer.tags(s)) <= 5
            ok += 1
    assert ok >= 6


def test_unsourced_number_is_rejected():
    t = next(t for t in config("facts")["topics"] if writer.scripted(t))
    s = writer.scripted(t)
    s["lines"][2]["text"] = "Yahan 777 log rehte hain."
    assert any("777" in p for p in writer.check(s))


def test_skip_filter_blocks_sensitive_news():
    assert writer.skip_reason("Murder case registered in Dhuri")
    assert writer.skip_reason("AAP rally in Dhuri ahead of election")
    assert not writer.skip_reason("New bus stand to open in Dhuri")


def test_seasonal_window_wraps_and_wins():
    t = {"id": "x", "window": ["12-29", "01-03"]}
    assert ops.window_open(t, datetime(2026, 12, 30, tzinfo=IST))
    assert ops.window_open(t, datetime(2027, 1, 2, tzinfo=IST))
    assert not ops.window_open(t, datetime(2027, 6, 1, tzinfo=IST))


def test_pillars_rotate_and_topics_do_not_repeat():
    hist, seen = [], []
    at = datetime(2027, 6, 10, tzinfo=IST)
    for _ in range(10):
        t = ops.pick_topic(hist, at)
        seen.append(t["id"])
        hist.append({"topic": t["id"], "pillar": t["pillar"], "created": at.isoformat()})
    assert len(set(seen)) == 10
    assert len({h["pillar"] for h in hist[:4]}) == 4      # out of season, the four evergreen pillars take turns


def test_slot_from_clock():
    assert ops.slot_now(datetime(2027, 1, 1, 7, 40, tzinfo=IST)) == "morning"
    assert ops.slot_now(datetime(2027, 1, 1, 18, 40, tzinfo=IST)) == "evening"


def test_unwrap_bing_redirect():
    url = "https://www.bing.com/news/apiclick.aspx?ref=x&url=https%3a%2f%2fexample.com%2fa%3fb%3d1&c=1"
    assert discover.unwrap(url) == "https://example.com/a?b=1"


def test_strangers_flags_invented_names():
    s = {"lines": [{"text": "Tab Rakesh Sharma ne kaha."}], "caption": "Dhuri news"}
    assert stories.strangers(s, "Dhuri station opened") == ["Rakesh", "Sharma"]


def test_hashtag_limit():
    t = next(t for t in config("facts")["topics"] if writer.scripted(t))
    assert len(writer.tags({**writer.scripted(t), "hashtags": [f"#T{i}" for i in range(20)]})) <= 5
