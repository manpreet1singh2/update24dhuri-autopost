"""Checks on the encoded file itself. Anything returned here blocks the reel."""
import hashlib
import json
import subprocess

from .core import load


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {}


def loudness(path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "volumedetect", "-vn", "-f", "null", "-"], capture_output=True, text=True)
    vals = {k: float(ln.split(":")[1].split()[0]) for ln in r.stderr.splitlines() for k in ("mean_volume", "max_volume") if k in ln}
    return vals.get("mean_volume", -99.0), vals.get("max_volume", -99.0)


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def check_video(path, script, cues, timing, expected):
    bad, info = [], probe(path)
    streams = {s["codec_type"]: s for s in info.get("streams", [])}
    if "video" not in streams:
        return ["file is corrupt or has no video"]
    v, dur = streams["video"], float(info["format"]["duration"])
    if (v["width"], v["height"]) != (1080, 1920):
        bad.append(f"resolution is {v['width']}x{v['height']}, not 1080x1920")
    if v["codec_name"] != "h264" or v["pix_fmt"] != "yuv420p":
        bad.append(f"video is {v['codec_name']}/{v['pix_fmt']}, not h264/yuv420p")
    if not 8 <= dur <= 60:
        bad.append(f"duration {dur:.1f}s is outside 8 to 60 s")
    if abs(dur - expected) > .25:
        bad.append(f"duration {dur:.1f}s, expected {expected:.1f}s")
    if "audio" not in streams:
        bad.append("audio is missing")
    else:
        if streams["audio"]["codec_name"] != "aac":
            bad.append("audio is not AAC")
        mean, peak = loudness(path)
        if mean < -32 or peak < -12:
            bad.append(f"audio is too quiet (mean {mean} dB)")
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", "-"], capture_output=True, text=True)
    if r.returncode or r.stderr.strip():
        bad.append("file does not decode cleanly")
    if " ".join(c[2] for c in cues) != " ".join(" ".join(x["text"].split()) for x in script["lines"]):
        bad.append("subtitles do not match the script")
    if len(timing) != len(script["lines"]) or any(b <= a for a, b in timing) or cues[-1][1] > dur:
        bad.append("subtitle timing is off")
    digest = sha(path)
    if any(h.get("sha256") == digest for h in load("history.json", [])):
        bad.append("identical to an earlier video")
    return bad
