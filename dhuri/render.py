"""Turn a script plus narration into a finished 1080x1920 H.264/AAC reel, cover, story and carousel."""
import re
import subprocess
from pathlib import Path

import numpy as np
import skia

from . import draw as d
from .core import config
from .draw import H, W

FPS = 30
SAFE_X, SAFE_TOP, SAFE_BOTTOM = 72, 230, 1560  # Reels UI covers the area outside this
GROUND, OUTRO = 1330, 1.9
_backgrounds = {}


def _tag(pen, script):
    col = d.PILLAR_COLOR[script["pillar"]]
    dark = col == d.MARIGOLD
    f = d.font(30, "SemiBold")
    label = script["pillar_label"].upper()
    w = f.measureText(label) + 56
    pen.rect(SAFE_X, SAFE_TOP, w, 56, 28, 0, fillc=col)
    pen.text(label, SAFE_X + 28, SAFE_TOP + 39, 30, d.INK if dark else d.WHITE, "SemiBold", "left")
    pen.text(config("settings")["brand"]["name"], W - SAFE_X, SAFE_TOP + 40, 32, d.INK, "Bold", "right")


def _headline(pen, text, t, y=352, size=96):
    size, lines = d.fit(text, size, W - 2 * SAFE_X - 60, 2)
    f = d.font(size)
    w = max(f.measureText(x) for x in lines) + 60
    h = size * .5 + len(lines) * size * 1.12
    with pen.scaled(SAFE_X, y, .86 + .14 * d.pop(t, 0.0, .25)):
        pen.rect(SAFE_X + 12, y - 8, w, h, 30, 0, fillc=d.INK)
        pen.rect(SAFE_X, y - 20, w, h, 30, 7, fillc=d.WHITE)
        for i, ln in enumerate(lines):
            pen.text(ln, SAFE_X + 30, y - 20 + size * 1.08 + i * size * 1.12, size, align="left")


def _chip(pen, text, t):
    if not text:
        return
    size, lines = d.fit(text, 50, 560, 1, "SemiBold")
    w = d.font(size, "SemiBold").measureText(lines[0]) + 60
    x, y = W - SAFE_X - w, 660
    with pen.scaled(x + w / 2, y + 42, d.pop(t, .55)):
        pen.rect(x, y, w, 84, 42, 6, fillc=d.MARIGOLD)
        pen.text(lines[0], x + 30, y + 59, size, weight="SemiBold", align="left")


def _background(pillar):
    """Sky, a far town and the ground. Drawn once per pillar and reused for every frame."""
    if pillar not in _backgrounds:
        tint = d.PILLAR_COLOR[pillar] & 0xFFFFFF
        s = skia.Surface(W, H)
        with s as c:
            sky = skia.GradientShader.MakeLinear(points=[(0, 0), (0, GROUND)], colors=[0xFFD9ECFF, 0xFFFFF6E6])
            c.drawRect(skia.Rect.MakeWH(W, H), skia.Paint(Shader=sky))
            c.drawRect(skia.Rect.MakeWH(W, H), d.fill(0x12000000 | tint))
            for cx, cy, k in ((150, 720, 1.0), (760, 600, .75), (990, 180, .9)):
                for ox, oy, r in ((-60, 8, 40), (0, -18, 58), (62, 6, 44)):
                    c.drawCircle(cx + ox * k, cy + oy * k, r * k, d.fill(0x99FFFFFF))
            x = -20
            for i, (bw, bh) in enumerate(((150, 190), (110, 130), (170, 240), (90, 150), (160, 175), (130, 260), (150, 140), (180, 200), (120, 150))):
                c.drawRect(skia.Rect.MakeLTRB(x, GROUND - bh, x + bw, GROUND), d.fill(0x22000000 | tint))
                if i % 3 == 2:
                    c.drawCircle(x + bw / 2, GROUND - bh, bw * .28, d.fill(0x22000000 | tint))
                for wy in range(GROUND - bh + 30, GROUND - 40, 56):
                    for wx in range(x + 24, x + bw - 30, 48):
                        c.drawRect(skia.Rect.MakeXYWH(wx, wy, 20, 28), d.fill(0x55FFFFFF))
                x += bw + 6
            for tx in (40, 330, 620, 900, 1060):
                c.drawCircle(tx, GROUND - 46, 58, d.fill(0x66568F5E))
            c.drawRect(skia.Rect.MakeLTRB(0, GROUND, W, H), d.fill(0xFFEBD3A2))
            c.drawRect(skia.Rect.MakeLTRB(0, GROUND, W, GROUND + 26), d.fill(0xFFDDBB80))
            for i in range(90):
                c.drawCircle((i * 197) % W, GROUND + 50 + (i * 83) % (H - GROUND - 70), 3 + i % 3, d.fill(0x33805A2A))
        _backgrounds[pillar] = s.makeImageSnapshot()
    return _backgrounds[pillar]


def phrases(text, limit=30):
    """Split a caption into short groups at sentence ends, then evenly, so no word is left alone."""
    out = []
    for sent in re.split(r"(?<=[.?!])\s+", text.strip()):
        words = sent.split()
        n = max(1, -(-len(" ".join(words)) // limit))
        target = len(" ".join(words)) / n
        cur = ""
        for w in words:
            if cur and n > 1 and len(cur) + len(w) / 2 > target:
                out.append(cur)
                cur, n = w, n - 1
            else:
                cur = f"{cur} {w}".strip()
        out += [cur] if cur else []
    return out


def caption_cues(script, timing):
    cues = []
    for line, (a, b) in zip(script["lines"], timing):
        ph = phrases(line["text"])
        total, x = sum(len(p) + 2 for p in ph), a
        for p in ph:
            dur = (b - a) * (len(p) + 2) / total
            cues.append((round(x, 3), round(x + dur, 3), p))
            x += dur
    return cues


def _cue_size(cue):
    try:
        return d.fit(cue, 58, W - 2 * SAFE_X - 40, 1, "SemiBold", 48)
    except ValueError:
        return d.fit(cue, 56, W - 2 * SAFE_X - 40, 2, "SemiBold")


def _caption(pen, cue, progress):
    """One caption card. The word being spoken gets a marigold highlight."""
    size, lines = _cue_size(cue)
    f = d.font(size, "SemiBold")
    words = cue.split()
    total, acc, now_ = sum(len(w) + 1 for w in words), 0, len(words) - 1
    for i, w in enumerate(words):
        acc += len(w) + 1
        if progress * total < acc:
            now_ = i
            break
    lh = size * 1.3
    wide = max(f.measureText(x) for x in lines) + 64
    top = 1462 - (len(lines) - 1) * lh / 2 - size * .5
    pen.rect((W - wide) / 2, top - 24, wide, len(lines) * lh + 36, 34, 6, fillc=d.WHITE)
    n, space = 0, f.measureText(" ")
    for i, ln in enumerate(lines):
        x, base = (W - f.measureText(ln)) / 2, top + size * .88 + i * lh
        for w in ln.split():
            ww = f.measureText(w)
            if n == now_:
                pen.rect(x - 10, base - size * .9, ww + 20, size * 1.2, 16, 0, fillc=d.MARIGOLD)
            pen.text(w, x, base, size, weight="SemiBold", align="left")
            x += ww + space
            n += 1


def mouth_levels(speech, n):
    """How open the host's mouth is on each video frame, from the narration's loudness."""
    step = 48000 / FPS
    rms = np.array([np.sqrt(np.mean(np.square(chunk))) if len(chunk := speech[int(i * step):int((i + 1) * step)]) else 0.0 for i in range(n)])
    peak = np.percentile(rms[rms > 0.005], 90) if (rms > 0.005).any() else 1.0
    return np.clip(rms / peak, 0, 1)


def frame(canvas, script, timing, cues, t, level=None):
    pen = d.Pen(canvas, int(t * 7))
    end = timing[-1][1] + .12
    if t >= end:
        canvas.drawImage(_background(script["pillar"]), 0, 0)
        return outro(pen, script, t - end)
    i = max(k for k, (a, _) in enumerate(timing) if k == 0 or t >= a - .12)
    line, start = script["lines"][i], timing[i][0] - .12 if i else 0
    lt = t - start
    stop = timing[i + 1][0] - .12 if i + 1 < len(timing) else end
    act = line.get("action", "talk")
    before = script["lines"][i - 1].get("action", "talk") if i else None

    # the camera: a slow push-in on every line, alternating sides, with a small punch on the cut
    zoom = 1 + .045 * d.ease(lt / max(.1, stop - start)) + (.03 * (1 - d.ease(lt / .22)) if i else 0)
    fx = W * (.38 if i % 2 == 0 else .62)
    canvas.save()
    canvas.translate(fx, GROUND)
    canvas.scale(zoom, zoom)
    canvas.translate(-fx, -GROUND)
    canvas.drawImage(_background(script["pillar"]), 0, 0)
    canvas.save()
    canvas.translate((1 - d.ease(lt / .3)) * 260 if i and line.get("art") != script["lines"][i - 1].get("art") else 0, GROUND)
    art = line.get("art", "scroll")
    if art == "calendar":
        d.calendar(pen, lt, line.get("big", ""), line.get("small", ""))
    else:
        d.PROPS[art](pen, lt)
    canvas.restore()
    pen.poly([(-40, GROUND + 4), (W + 40, GROUND + 4)], 7)
    # walk on at the start of a "walk" beat, then stand and explain
    x, a2 = 222, act
    if act == "walk":
        k = d.clamp(lt / 1.0)
        x, a2 = -110 + 332 * k, "walk" if k < 1 else "point"
        before = None if k < 1 else "walk"
    d.host(pen, x, GROUND, lt, a2, 1, line.get("mood", "happy"), 1.28, level, before)
    canvas.restore()

    _tag(pen, script)
    _headline(pen, line["head"], lt)
    _chip(pen, line.get("chip"), lt)
    for a, b, txt in cues:
        if a <= t < b:
            _caption(pen, txt, (t - a) / (b - a))
    total = end + OUTRO
    pen.rect(0, 0, W, 12, 0, 0, fillc=0x22000000)
    pen.rect(0, 0, W * t / total, 12, 0, 0, fillc=d.PILLAR_COLOR[script["pillar"]])


def outro(pen, script, t):
    k = .7 + .3 * d.pop(t, 0, .3)
    with pen.scaled(W / 2, 560, k):
        pen.c.save()
        pen.c.translate(W / 2 - 230, 250)
        d.mark(pen, 460)
        pen.c.restore()
    b = config("settings")["brand"]
    pen.text(b["name"], W / 2, 820, 92)
    pen.text(b["tagline"], W / 2, 895, 46, d.GREY, "SemiBold")
    with pen.scaled(W / 2, 985, .6 + .4 * d.pop(t, .35)):
        pen.rect(W / 2 - 300, 935, 600, 100, 50, 7, fillc=d.MARIGOLD)
        pen.text("Follow @" + b["handle"], W / 2, 1001, 44)
    grave = script.get("serious")
    d.host(pen, W / 2, 1640, t, "talk" if grave else "wave", 1, "serious" if grave else "happy", 1.15, 0)


def _surface():
    return skia.Surface(W, H)


def _jpeg(surface, path):
    surface.makeImageSnapshot().save(str(path), skia.kJPEG)


def cover(script, path):
    s = _surface()
    with s as c:
        c.clear(d.PILLAR_COLOR[script["pillar"]])
        pen = d.Pen(c, 3)
        fg = d.INK if script["pillar"] == "facts" else d.WHITE
        size, lines = d.fit(script["cover_title"], 150, W - 160, 4)
        for i, ln in enumerate(lines):
            pen.text(ln, 80, 470 + i * size * 1.08, size, fg, align="left")
        pen.rect(0, 1180, W, H, 0, 0, fillc=d.PAPER)
        c.save()
        c.translate(0, 1560)
        line = script["lines"][min(1, len(script["lines"]) - 1)]
        (d.calendar(pen, 9, line.get("big", ""), line.get("small", "")) if line["art"] == "calendar" else d.PROPS[line["art"]](pen, 2.1))
        c.restore()
        pen.poly([(0, 1564), (W, 1564)], 7)
        d.host(pen, 222, 1560, 1.6, "talk" if script.get("serious") else "wave", 1, "serious" if script.get("serious") else "happy", 1.2, 0)
        pen.text(config("settings")["brand"]["name"], W / 2, 1690, 52)
    _jpeg(s, path)


def srt(cues, path):
    def ts(x):
        ms = round(x * 1000)
        return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"
    Path(path).write_text("\n".join(f"{i}\n{ts(a)} --> {ts(b)}\n{t}\n" for i, (a, b, t) in enumerate(cues, 1)), encoding="utf-8")


def video(script, timing, wav, path, speech=None):
    cues = caption_cues(script, timing)
    total = timing[-1][1] + .12 + OUTRO
    n = int(total * FPS)
    levels = None if speech is None else mouth_levels(speech, n)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
           "-g", "60", "-flags", "+cgop", "-maxrate", "8M", "-bufsize", "16M",     # Meta's Reels spec: closed GOP,
           "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2", "-t", f"{n / FPS:.3f}",    # AAC at 128k
           "-movflags", "+faststart", "-use_editlist", "0", str(path)]                              # and no edit lists
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    buf = np.zeros((H, W, 4), np.uint8)
    surf = skia.Surface.MakeRasterDirect(skia.ImageInfo.Make(W, H, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType), buf)
    try:
        for f in range(n):
            frame(surf.getCanvas(), script, timing, cues, f / FPS, None if levels is None else float(levels[f]))
            proc.stdin.write(buf.tobytes())
    finally:
        proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg failed to encode the reel")
    return cues, total
