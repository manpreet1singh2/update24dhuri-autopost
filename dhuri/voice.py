"""Narration and music.

Engines, tried in the order set in config/settings.yml:
  voxcpm  VoxCPM2 (Apache-2.0), the engine inside allmybusinessorg/Freeelevenlabs.
          Best quality, 48 kHz, needs `pip install voxcpm` and about 5 GB of weights.
  kokoro  Kokoro-82M (Apache-2.0). Small, runs quickly on any CPU.
Music is synthesised here from scratch, so there is no track to license.
"""
import os
import subprocess
from pathlib import Path

import numpy as np

SR = 48000
CACHE = Path(__file__).parent.parent / ".cache"
REF_LINE = "नमस्ते दोस्तों, मैं हूँ आपका लोकल दोस्त। चलिए, आज अपने शहर को थोड़ा और क़रीब से देखते हैं।"
_engine = {}


class VoiceUnavailable(RuntimeError):
    pass


def _resample(a, sr):
    """Band-limited (FFT) resampling: no metallic images, unlike straight-line interpolation."""
    a = np.asarray(a, np.float32)
    if sr == SR or not len(a):
        return a
    pad = np.concatenate([a, np.zeros(sr // 10, np.float32)])
    n = int(round(len(pad) * SR / sr))
    out = np.fft.irfft(np.fft.rfft(pad), n) * (n / len(pad))
    return out[: int(len(a) * SR / sr)].astype(np.float32)


def _trim(a, pad=.05):
    """Cut the dead air a speech engine leaves at both ends, so lines follow each other tightly."""
    loud = np.flatnonzero(np.abs(a) > .015 * max(1e-6, float(np.abs(a).max())))
    if not len(loud):
        return a
    return a[max(0, loud[0] - int(pad * SR)): loud[-1] + int(pad * SR)]


def split_by_pauses(a, weights):
    """Cut one long reading back into its lines at the pauses. `weights` are the lines' lengths.
    None when the pauses do not clearly match the lines, so the caller can voice them one by one."""
    hop = SR // 100
    rms = np.array([np.sqrt(np.mean(np.square(a[i:i + hop]))) for i in range(0, len(a) - hop, hop)])
    if not len(rms) or rms.max() <= 0:
        return None
    quiet = rms < .06 * np.percentile(rms, 95)
    voiced = np.flatnonzero(~quiet)
    first, last = voiced[0], voiced[-1]
    runs, i = [], first
    while i <= last:
        if quiet[i]:
            j = i
            while j <= last and quiet[j]:
                j += 1
            if j - i >= 18:
                runs.append((i, j))
            i = j
        else:
            i += 1
    share = np.cumsum(weights) / np.sum(weights)
    cuts, used = [], -1
    for k in share[:-1]:
        want = first + k * (last - first)
        options = [(min(e - s, 80) - .25 * abs((s + e) / 2 - want), n) for n, (s, e) in enumerate(runs) if n > used]
        if not options:
            return None
        used = max(options)[1]
        cuts.append(runs[used])
    edges = [first] + [x for s, e in cuts for x in (s, e)] + [last + 1]
    spans = list(zip(edges[::2], edges[1::2]))
    total = sum(e - s for s, e in spans)
    for (s, e), w in zip(spans, weights):
        ratio = (e - s) / (total * w / sum(weights))
        if not .55 <= ratio <= 1.7:
            return None
    return [_trim(a[max(0, s * hop - hop * 4): e * hop + hop * 6]) for s, e in spans]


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


def _read_lines(name, lines, cfg):
    """One clip per line. Gemini reads the whole script in one go (natural flow, one request of the
    free quota instead of eight); if that cannot be cut cleanly it reads line by line."""
    if name == "gemini":
        whole = ENGINES[name]("\n\n".join(ln["say"] for ln in lines), cfg)
        clips = split_by_pauses(whole, [len(ln["say"]) for ln in lines])
        if clips:
            return clips
    return [_trim(ENGINES[name](ln["say"], cfg)) for ln in lines]


def narrate(lines, cfg, gap=0.2, lead=0.15):
    """Return (samples, [(start, end)], engine). One engine voices the whole reel."""
    order = [e for e in (os.environ.get("VOICE_ENGINE") or ",".join(cfg["engines"])).split(",") if e]
    errors = []
    for name in order:
        try:
            parts, timing, t = [np.zeros(int(lead * SR), np.float32)], [], lead
            for ln, a in zip(lines, _read_lines(name, lines, cfg)):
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


def _filter(a, chain):
    """Run samples through an ffmpeg audio filter chain."""
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af", chain,
                        "-f", "f32le", "-ar", str(SR), "-ac", "1", "-"], input=a.astype(np.float32).tobytes(), capture_output=True)
    if r.returncode:
        raise RuntimeError(f"ffmpeg audio filter failed: {r.stderr.decode()[:200]}")
    return np.frombuffer(r.stdout, np.float32).copy()


def whoosh(seed=0):
    n = int(.28 * SR)
    x = np.linspace(0, 1, n)
    noise = np.random.default_rng(seed).standard_normal(n)
    smooth = np.convolve(noise, np.ones(24) / 24, "same")
    air = smooth * (1 - x) + (noise - smooth) * .25 * x     # the sweep gets brighter as it goes
    out = air * np.sin(np.pi * x) ** 2
    return (out / max(1e-6, np.abs(out).max())).astype(np.float32)


def mix(narration, seconds, path, seed=0, music_gain=0.11, cuts=()):
    """Voice (cleaned and levelled), ducked music and a soft whoosh on every scene change,
    mastered to -14 LUFS, the loudness Reels play at."""
    import soundfile as sf
    n = int(seconds * SR)
    voice = _filter(narration, "highpass=f=75,equalizer=f=220:t=q:w=1:g=-2,equalizer=f=3200:t=q:w=1:g=2.5,"
                               "acompressor=threshold=-20dB:ratio=3:attack=6:release=130")
    v = np.zeros(n, np.float32)
    v[: min(n, len(voice))] = voice[:n]
    v *= .82 / max(1e-6, np.abs(v).max())
    env = np.convolve(np.abs(v[::480]), np.ones(40) / 40, "same")
    duck = 1 - .6 * np.clip(np.interp(np.arange(n) / 480, np.arange(len(env)), env) * 8, 0, 1)
    out = v + music(seconds, seed) * music_gain * duck * 1.5
    sweep = whoosh(seed) * .09
    for t in cuts:
        i = max(0, int((t - .14) * SR))
        out[i:i + len(sweep)] += sweep[: max(0, n - i)]
    out = _filter(np.clip(out, -1, 1), "loudnorm=I=-14:TP=-1.5:LRA=11")
    sf.write(path, out[:n], SR)
