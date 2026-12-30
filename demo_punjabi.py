"""Make ONE Punjabi demo reel (Gurmukhi narration by Gemini speech) and save it to demo/. Nothing is posted."""
import os
from pathlib import Path

from dhuri import render, voice, writer
from dhuri.core import config

SRC = [{"id": "manjit-bawa", "facts": ["Manjit Bawa was born in Dhuri in 1941.", "He studied at the College of Art, New Delhi.", "He worked as a silkscreen printer in Britain.", "He won the Lalit Kala Akademi National Award in 1980.", "He died on 29 December 2008."]}]
L = [  # (subtitle in Roman Punjabi, narration in Gurmukhi, headline, art, action, chip)
    ("Dhuri de Manjit Bawa nu jande ho?", "ਧੂਰੀ ਦੇ ਮਨਜੀਤ ਬਾਵਾ ਨੂੰ ਜਾਣਦੇ ਹੋ?", "Manjit Bawa", "palette", "point", ""),
    ("Oh Dhuri ch 1941 ch jamme sann.", "ਉਹ ਧੂਰੀ ਵਿੱਚ ਉੱਨੀ ਸੌ ਇਕਤਾਲੀ ਵਿੱਚ ਜੰਮੇ ਸਨ।", "Janam 1941", "palette", "talk", "1941"),
    ("Unhan Delhi de College of Art ch padhai keeti.", "ਉਹਨਾਂ ਨੇ ਦਿੱਲੀ ਦੇ ਕਾਲਜ ਆਫ਼ ਆਰਟ ਵਿੱਚ ਪੜ੍ਹਾਈ ਕੀਤੀ।", "Delhi College of Art", "palette", "walk", ""),
    ("Fer Britain ch silkscreen printer varge kam keeta.", "ਫਿਰ ਬਰਤਾਨੀਆ ਵਿੱਚ ਸਿਲਕਸਕਰੀਨ ਪ੍ਰਿੰਟਰ ਵਜੋਂ ਕੰਮ ਕੀਤਾ।", "Britain ch kam", "palette", "talk", ""),
    ("1980 ch Lalit Kala Akademi da National Award milia.", "ਉੱਨੀ ਸੌ ਅੱਸੀ ਵਿੱਚ ਲਲਿਤ ਕਲਾ ਅਕਾਦਮੀ ਦਾ ਨੈਸ਼ਨਲ ਐਵਾਰਡ ਮਿਲਿਆ।", "National Award", "palette", "jump", "1980"),
    ("29 December 2008 nu oh Delhi ch vichhad gaye.", "ਉਨੱਤੀ ਦਸੰਬਰ ਦੋ ਹਜ਼ਾਰ ਅੱਠ ਨੂੰ ਉਹ ਦਿੱਲੀ ਵਿੱਚ ਵਿਛੜ ਗਏ।", "29 Dec 2008", "palette", "shrug", ""),
    ("Tuhanu Dhuri da kehda kalakar sab ton vadh pasand hai?", "ਤੁਹਾਨੂੰ ਧੂਰੀ ਦਾ ਕਿਹੜਾ ਕਲਾਕਾਰ ਸਭ ਤੋਂ ਵੱਧ ਪਸੰਦ ਹੈ?", "Tum batao", "palette", "point", ""),
]
script = {"id": "demo-punjabi-2", "pillar": "culture", "kind": "topic", "title": "Manjit Bawa ki kahani", "cover_title": "Manjit Bawa ki kahani",
          "caption": "Dhuri de painter Manjit Bawa.", "hashtags": ["#Dhuri", "#Update24Dhuri"],
          "lines": [{"text": a, "say": b, "head": c, "art": d, "action": e, "mood": "wow" if i == 0 else "happy", **({"chip": f} if f else {})} for i, (a, b, c, d, e, f) in enumerate(L)]}
writer.finish(script, SRC[0]["facts"], [{"label": "Wikipedia", "url": "https://en.wikipedia.org/wiki/Manjit_Bawa", "checked_at": "2026-12-30"}])
cfg = config("settings")["voice"]
os.environ["VOICE_ENGINE"] = "gemini"
speech, timing, engine = voice.narrate(script["lines"], cfg, gap=.3)
total = timing[-1][1] + .12 + render.OUTRO
out = Path("demo"); out.mkdir(exist_ok=True)
wav, mp4 = out / "punjabi-demo3.wav", out / "punjabi-demo3.mp4"
voice.mix(speech, total, wav, 7)
render.video(script, timing, wav, mp4)
wav.unlink()
print(f"demo ready: {mp4} {total:.1f}s voice={engine}")
