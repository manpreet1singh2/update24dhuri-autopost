from datetime import datetime, timedelta

import numpy as np

from dhuri import core, discover, meta, ops, render, stories, voice, writer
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
    assert writer.skip_reason("Rape case registered in Dhuri")
    assert writer.is_serious("Murder case registered in Dhuri") and not writer.skip_reason("AAP rally in Dhuri ahead of election")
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


def test_captions_keep_every_word_around_decimals():
    text = "Ab 2.5 lakh ka fund hai, pehle 3.5 tha. Kaisa laga?"
    assert " ".join(render.phrases(text)) == text


def test_axis_word_alone_is_not_dhuri():
    assert not discover.about_dhuri("विकास की धुरी बना यह राज्य", "search")
    assert discover.about_dhuri("संगरूर के धुरी में नया पार्क", "search")


def test_trusted_needs_the_real_publisher():
    assert not stories.trusted({"source": "Punjab Kesari Fan Blog", "source_url": "https://example.com/a"})
    assert stories.trusted({"source": "Hindustan Times", "source_url": "https://news.google.com/x"})
    assert stories.trusted({"source": "x", "source_url": "https://www.tribuneindia.com/a"})


def test_one_reading_is_cut_back_into_lines():
    sr = voice.SR
    tone = lambda s: (.5 * np.sin(np.arange(int(s * sr)) * .05)).astype(np.float32)
    quiet = lambda s: np.zeros(int(s * sr), np.float32)
    audio = np.concatenate([tone(1), quiet(.5), tone(2), quiet(.5), tone(1)])
    clips = voice.split_by_pauses(audio, [10, 20, 10])
    assert [round(len(c) / sr) for c in clips] == [1, 2, 1]
    assert voice.split_by_pauses(tone(4), [10, 20, 10]) is None


def test_dry_run_does_not_block_the_real_post(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "DATA", tmp_path)
    today = ops.slot_day()
    core.save("posts.json", [{"date": today, "slot": "morning", "status": "dry_run"}])
    monkeypatch.setattr(ops, "choose", lambda *a: None)

    class M:
        def missing(self): return []
        def check_accounts(self): return "", "x"

    with core.Run("t") as run:
        ops.run_slot(run, "morning", meta=M(), skip_discover=True)
    assert run.r["status"] == "failed"      # it went on to choose a script instead of skipping


def test_breaking_takes_newest_dhuri_news_only(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "DATA", tmp_path)
    ago = lambda h: core.iso(core.now() - timedelta(hours=h))
    lead = lambda i, title, h, src="Hindustan Times": {"id": i, "title": title, "published": ago(h), "source": src, "source_url": "https://news.google.com/x"}
    leads = [lead("a", "Dhuri bus stand work begins", 5), lead("b", "Dhuri mein bijli band rahegi kal", 1),
             lead("c", "Punjab exam dates out", 1), lead("d", "Dhuri purani khabar library", 30), lead("e", "Murder in Dhuri market", 1, "Random Blog")]
    assert [x["id"] for x in stories.ranked(leads, breaking=True)] == ["b", "a"]
    assert [x["id"] for x in stories.ranked(leads)] == ["b", "a", "d"]
    core.save("history.json", [{"id": "news-z", "title": "ਧੂਰੀ ਵਿੱਚ ਨਵਾਂ ਬੱਸ ਅੱਡਾ ਬਣੇਗਾ ਜਲਦੀ", "created": ago(2)}])
    assert not stories.ranked([lead("f", "ਧੂਰੀ ਵਿੱਚ ਜਲਦੀ ਬਣੇਗਾ ਨਵਾਂ ਬੱਸ ਅੱਡਾ", 1)], breaking=True)


def test_breaking_waits_between_reels():
    recent = [{"created": core.iso(), "status": "published"}]
    assert ops.too_soon(recent, []) and not ops.too_soon([], [])


def test_punjabi_headlines_get_their_own_ids():
    assert discover.lead_id("Punjab News: ਧੂਰੀ ਖ਼ਬਰ", "u") != discover.lead_id("Punjab News: ਧੂਰੀ ਹਾਦਸਾ", "u")


def test_there_is_always_a_reel_even_with_no_news_and_no_model(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "DATA", tmp_path)
    monkeypatch.setattr(stories, "available", lambda: False)
    hist = [{"topic": t["id"], "pillar": t["pillar"], "created": core.iso()} for t in config("facts")["topics"]]
    with core.Run("t") as run:
        assert ops.choose(run, hist)


def test_a_late_evening_run_stays_on_its_own_day():
    late = datetime(2027, 1, 2, 1, 38, tzinfo=IST)
    assert ops.slot_now(late) == "evening" and ops.slot_day(late) == "2027-01-01"


def test_instagram_upload_is_retried_in_a_new_container():
    made, sent = [], []

    class M(meta.Meta):
        def ig_find(self, marker): return None
        def call(self, method, path, **kw):
            if path.endswith("content_publishing_limit"): return {"data": [{}]}
            if path.endswith("/media"): made.append(1); return {"id": f"c{len(made)}"}
            return {"id": "m", "status_code": "FINISHED"}
        def _upload(self, url, path, token):
            sent.append(url)
            if len(sent) == 1: raise core.HttpError("HTTP 400 ProcessingFailedError", 400)

    r = M(token="t", ig_id="1", wait=0).ig_reel("v.mp4", "c", "ref", {}, lambda: None)
    assert r["id"] == "m" and len(made) == 2 and sent[1].endswith("c2")


def test_a_script_that_cannot_be_made_is_replaced(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "DATA", tmp_path)
    topic = next(t for t in config("facts")["topics"] if writer.scripted(t))
    made = []

    def make(script, run, folder=None):
        made.append(script["topic"])
        if len(made) == 1:
            raise ValueError("text does not fit")
        return {"video": "v.mp4", "sha256": "x", "seconds": 20}

    monkeypatch.setattr(ops, "choose", lambda *a: writer.scripted(topic))
    monkeypatch.setattr(ops, "make", make)
    with core.Run("t") as run:
        ops.run_slot(run, "morning", dry=True, meta=object(), skip_discover=True)
    assert len(made) == 2 and made[0] != made[1] and run.r["processed"] == 1
