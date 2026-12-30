"""Narration and music.

Engines, tried in the order set in config/settings.yml:
  voxcpm  VoxCPM2 (Apache-2.0), the engine inside allmybusinessorg/Freeelevenlabs.
          Best quality, 48 kHz, needs `pip install voxcpm` and about 5 GB of weights.
  kokoro  Kokoro-82M (Apache-2.0). Small, runs quickly on any CPU.
Music is synthesised here from scratch, so there is no track to license.
"""
import os
from pathlib import Path

import numpy as np

SR = 48000
CACHE = Path(__file__).parent.parent / ".cache"
REF_LINE = "नमस्ते दोस्तों, मैं हूँ आपका लोकल दोस्त। चलिए, आज अपने शहर को थोड़ा और क़रीब से देखते हैं।"
_engine = {}


class VoiceUnavailable(RuntimeError):
    pass


def _resample(a, sr):
    if sr == SR:
        return a.astype(np.float32)
    n = int(len(a) * SR / sr)
    return np.interp(np.arange(n) * sr / SR, np.arange(len(a)), a).astype(np.float32)


def _kokoro(text, cfg):
    if "kokoro" not in _engine:
        model, voices = CACHE / "models/kokoro-v1.0.onnx", CACHE / "models/voices-v1.0.bin"
        if not model.exists():
            raise VoiceUnavailable("Kokoro model missing; run: python -m dhuri setup")
        from kokoro_onnx import Kokoro
        _engine["kokoro"] = Kokoro(str(model), str(voices))
    a, sr = _engine["kokoro"].create(text, voice=cfg["kokoro_voice"], speed=cfg["speed"], lang="hi")
    return _resample(a, sr)


def _voxcpm(text, cfg):
    if "voxcpm" not in _engine:
        try:
            from voxcpm import VoxCPM
        except ImportError as e:
            raise VoiceUnavailable("voxcpm is not installed") from e
        import soundfile as sf
        _engine["voxcpm"] = VoxCPM.from_pretrained("openbmb/VoxCPM2", load_denoiser=False)
        # A fixed synthetic reference keeps the same host voice in every reel. No real person is cloned.
        ref = CACHE / "host-reference.wav"
        if not ref.exists():
            sf.write(ref, _kokoro(REF_LINE, cfg), SR)
        _engine["ref"] = str(ref)
    m = _engine["voxcpm"]
    a = m.generate(text=text, reference_wav_path=_engine["ref"], inference_timesteps=cfg.get("voxcpm_steps", 10))
    return _resample(np.asarray(a, np.float32).squeeze(), m.tts_model.sample_rate)


def _gemini(text, cfg):
    """Google's Gemini speech models. They speak real Punjabi (Gurmukhi) as well as Hindi; used when VOICE_ENGINE=gemini.
    Newest models first; a model that is busy, out of quota or returns no audio hands over to the next."""
    import base64
    import re
    from .core import http, HttpError
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise VoiceUnavailable("GEMINI_API_KEY is not set")
    head = {"x-goog-api-key": key}
    base = "https://generativelanguage.googleapis.com/v1beta/"
    if "gemini_tts" not in _engine:
        names = [m["name"] for m in http("GET", base + "models?pageSize=200", headers=head).get("models", []) if "tts" in m["name"].lower()]
        if not names:
            raise VoiceUnavailable("this Gemini key has no text-to-speech model")
        first = [os.environ["GEMINI_TTS_MODEL"]] if os.environ.get("GEMINI_TTS_MODEL") else []
        _engine["gemini_tts"] = first + sorted(names, key=lambda n: ("pro" in n, "lite" in n, -float((re.search(r"gemini-(\d+\.\d+)", n) or [0, 0])[1])))
    prompt = text  # no instruction prefix: the model reads aloud whatever it is given
    errors = []
    for model in _engine["gemini_tts"]:
        try:
            r = http("POST", base + (model if model.startswith("models/") else "models/" + model) + ":generateContent", retries=2, timeout=180, headers=head,
                     json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseModalities": ["AUDIO"],
                           "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": cfg.get("gemini_voice", "Kore")}}}}})
            part = r["candidates"][0]["content"]["parts"][0]["inlineData"]
        except (HttpError, KeyError, IndexError) as e:
            errors.append(f"{model}: {type(e).__name__} {str(e)[:120]}")
            continue
        rate = int((part.get("mimeType", "").split("rate=") + ["24000"])[1].split(";")[0])
        pcm = np.frombuffer(base64.b64decode(part["data"]), np.int16).astype(np.float32) / 32768
        return _resample(pcm, rate)
    raise VoiceUnavailable("no Gemini speech model gave audio: " + " | ".join(errors))


ENGINES = {"voxcpm": _voxcpm, "kokoro": _kokoro, "gemini": _gemini}


def narrate(lines, cfg, gap=0.22, lead=0.25):
    """Return (samples, [(start, end)], engine). One engine voices the whole reel."""
    order = [e for e in (os.environ.get("VOICE_ENGINE") or ",".join(cfg["engines"])).split(",") if e]
    errors = []
    for name in order:
        try:
            parts, timing, t = [np.zeros(int(lead * SR), np.float32)], [], lead
            for ln in lines:
                a = ENGINES[name](ln["say"], cfg)
                if len(a) < SR * .3 or float(np.abs(a).max()) < .01:
                    raise VoiceUnavailable(f"{name} returned silence for {ln['text']!r}")
                timing.append((t, t + len(a) / SR))
                parts += [a, np.zeros(int(gap * SR), np.float32)]
                t += len(a) / SR + gap
            return np.concatenate(parts), timing, name
        except Exception as e:  # fall through to the next engine, keep the reason
            errors.append(f"{name}: {type(e).__name__}: {e}")
    raise VoiceUnavailable("; ".join(errors))


def music(seconds, seed=0, bpm=96):
    """Original plucked groove in a major pentatonic scale."""
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    out, beat = np.zeros(n + SR * 2, np.float32), 60 / bpm
    scale = 220 * 2 ** (np.array([0, 2, 4, 7, 9, 12, 14, 16]) / 12) * 2 ** (rng.integers(-2, 3) / 12)
    motif = [rng.integers(0, 8, 8) for _ in range(2)]

    def add(t0, sig, vol):
        i = int(t0 * SR)
        if i < n:
            out[i:i + len(sig)] += (sig * vol)[: len(out) - i]

    def pluck(f, dur=.9):
        x = np.arange(int(dur * SR)) / SR
        return sum(np.sin(2 * np.pi * f * k * x) * np.exp(-x * (4 + 2.5 * k)) / k for k in range(1, 6)).astype(np.float32)

    x = np.arange(int(.22 * SR)) / SR
    kick = (np.sin(2 * np.pi * (48 * x + 9 * (1 - np.exp(-x * 30)))) * np.exp(-x * 17)).astype(np.float32)
    hat = (np.diff(rng.standard_normal(int(.05 * SR) + 1)) * np.exp(-np.arange(int(.05 * SR)) / SR * 90)).astype(np.float32)
    for b in range(int(seconds / beat) + 1):
        t, bar = b * beat, b // 4
        if b % 2 == 0:
            add(t, kick, .8)
        add(t + beat / 2, hat, .10)
        for h in (0, 1):
            k = (b % 4) * 2 + h
            if rng.random() < (.85 if h == 0 else .5):
                add(t + h * beat / 2, pluck(scale[motif[bar % 2][k]]), .22)
        if b % 4 == 0:
            add(t, pluck(scale[[0, 3, 4, 3][bar % 4]] / 2, 2.0), .4)
    out = out[:n]
    fade = int(min(1.2, seconds / 4) * SR)
    out[-fade:] *= np.linspace(1, 0, fade)
    return out / max(1e-6, np.abs(out).max())


def mix(narration, seconds, path, seed=0, music_gain=0.11):
    import soundfile as sf
    n = int(seconds * SR)
    v = np.zeros(n, np.float32)
    v[: min(n, len(narration))] = narration[:n]
    v *= .82 / max(1e-6, np.abs(v).max())
    env = np.convolve(np.abs(v[::480]), np.ones(40) / 40, "same")
    duck = 1 - .55 * np.clip(np.interp(np.arange(n) / 480, np.arange(len(env)), env) * 8, 0, 1)
    sf.write(path, np.clip(v + music(seconds, seed) * music_gain * duck * 1.6, -.98, .98), SR)
