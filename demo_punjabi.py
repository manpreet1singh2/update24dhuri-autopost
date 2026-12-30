"""Make ONE Punjabi demo reel (Gurmukhi narration by Gemini speech) and save it to demo/. Nothing is posted."""
import os
from pathlib import Path

from dhuri import render, voice, writer
from dhuri.core import config

SRC = [{"id": "railway-1905", "facts": ["Dhuri Junction railway station opened in 1905 on the Ludhiana to Jakhal line."]}]
L = [  # (subtitle in Roman Punjabi, narration in Gurmukhi, headline, art, action, chip)
    ("Dhuri da station 1905 ton chalda pea e!", "ਧੂਰੀ ਦਾ ਸਟੇਸ਼ਨ ਉੱਨੀ ਸੌ ਪੰਜ ਤੋਂ ਚੱਲਦਾ ਪਿਆ ਏ!", "Dhuri Junction", "railway", "point", "1905"),
    ("Pehlan othe sirf ik hi track hunda si.", "ਪਹਿਲਾਂ ਉੱਥੇ ਸਿਰਫ਼ ਇੱਕ ਹੀ ਟਰੈਕ ਹੁੰਦਾ ਸੀ।", "Sirf ik track", "railway", "talk", ""),
    ("Eh Ludhiana ton Jakhal wali line te bneya si.", "ਇਹ ਲੁਧਿਆਣਾ ਤੋਂ ਜਾਖਲ ਵਾਲੀ ਲਾਈਨ ਉੱਤੇ ਬਣਿਆ ਸੀ।", "Ludhiana ton Jakhal", "railway", "walk", ""),
    ("Baad ch Bathinda ton Rajpura wali line v judd gayi.", "ਬਾਅਦ ਵਿੱਚ ਬਠਿੰਡਾ ਤੋਂ ਰਾਜਪੁਰਾ ਵਾਲੀ ਲਾਈਨ ਵੀ ਜੁੜ ਗਈ।", "Nawi line judi", "railway", "talk", ""),
    ("Isi karke Dhuri junction ban gya.", "ਇਸੇ ਕਰਕੇ ਧੂਰੀ ਜੰਕਸ਼ਨ ਬਣ ਗਿਆ।", "Ban gya junction", "railway", "jump", ""),
    ("Station da code DUI hai, yaad rakheo.", "ਸਟੇਸ਼ਨ ਦਾ ਕੋਡ ਡੀ ਯੂ ਆਈ ਹੈ, ਯਾਦ ਰੱਖਿਓ।", "Code: DUI", "railway", "point", "DUI"),
    ("Tuhadi Dhuri station naal sab ton purani yaad kehdi aa?", "ਧੂਰੀ ਸਟੇਸ਼ਨ ਨਾਲ ਤੁਹਾਡੀ ਸਭ ਤੋਂ ਪੁਰਾਣੀ ਯਾਦ ਕਿਹੜੀ ਹੈ?", "Tum batao", "railway", "shrug", ""),
]
script = {"id": "demo-punjabi", "pillar": "history", "kind": "topic", "title": "Dhuri Junction ki kahani", "cover_title": "Dhuri Junction ki kahani",
          "caption": "Dhuri Junction 1905 ton. Tuhadi sab ton purani yaad kehdi aa?", "hashtags": ["#Dhuri", "#Update24Dhuri"],
          "lines": [{"text": a, "say": b, "head": c, "art": d, "action": e, "mood": "wow" if i == 0 else "happy", **({"chip": f} if f else {})} for i, (a, b, c, d, e, f) in enumerate(L)]}
writer.finish(script, SRC[0]["facts"], [{"label": "Wikipedia", "url": "https://en.wikipedia.org/wiki/Dhuri_Junction_railway_station", "checked_at": "2026-12-30"}])
cfg = config("settings")["voice"]
os.environ["VOICE_ENGINE"] = "gemini"
speech, timing, engine = voice.narrate(script["lines"], cfg, gap=.3)
total = timing[-1][1] + .12 + render.OUTRO
out = Path("demo"); out.mkdir(exist_ok=True)
wav, mp4 = out / "punjabi-demo.wav", out / "punjabi-demo.mp4"
voice.mix(speech, total, wav, 7)
render.video(script, timing, wav, mp4)
wav.unlink()
print(f"demo ready: {mp4} {total:.1f}s voice={engine}")
