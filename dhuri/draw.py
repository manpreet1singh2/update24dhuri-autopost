"""Hand-drawn line-art kit: brand palette, text, the stickman host and scene props.

The look follows the "minimal line art" direction of
github.com/doorlessai/stickman-video-director (MIT): warm paper, fine ink lines,
whole-body acting. All drawing code here is original.
"""
import math
import os
from pathlib import Path

import skia

W, H = 1080, 1920
INK, PAPER = 0xFF1B1B1F, 0xFFFBF7EE
MARIGOLD, BRICK, LEAF, COBALT = 0xFFFFB000, 0xFFE4432D, 0xFF1E8A5A, 0xFF2456E6
SKY, SAND, WHITE, GREY = 0xFFCFE3F7, 0xFFF1E3C6, 0xFFFFFFFF, 0xFF6B6A70
PILLAR_COLOR = {"old_vs_new": COBALT, "history": BRICK, "updates": LEAF, "facts": MARIGOLD, "culture": 0xFF8E3B9E}
FONT_DIR = Path(os.environ.get("DHURI_FONTS", Path(__file__).parent.parent / ".cache/fonts"))
_faces = {}


def font(size, weight="Bold"):
    if weight not in _faces:
        face = skia.Typeface.MakeFromFile(str(FONT_DIR / f"Poppins-{weight}.ttf"))
        if face is None:
            raise FileNotFoundError(f"Poppins-{weight}.ttf missing in {FONT_DIR}; run: python -m dhuri setup")
        _faces[weight] = face
    return skia.Font(_faces[weight], size)


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def pop(t, start, dur=0.35):
    """0 to 1 with a small overshoot, for things that spring onto the page."""
    x = clamp((t - start) / dur)
    return 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2 if x < 1 else 1.0


def fill(color):
    return skia.Paint(Color=color, AntiAlias=True)


def ink(width=7, color=INK, seed=0, rough=1.6):
    p = skia.Paint(Color=color, AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=width,
                   StrokeCap=skia.Paint.kRound_Cap, StrokeJoin=skia.Paint.kRound_Join)
    if rough:
        p.setPathEffect(skia.PathEffect.MakeCompose(
            skia.CornerPathEffect.Make(18), skia.DiscretePathEffect.Make(26, rough, seed)))
    return p


class Pen:
    """Canvas wrapper. `seed` changes a few times a second so lines gently 'boil'."""

    def __init__(self, canvas, seed=0):
        self.c, self.seed = canvas, seed

    def poly(self, pts, width=7, color=INK, close=False, fillc=None):
        path = skia.Path()
        path.moveTo(*pts[0])
        for q in pts[1:]:
            path.lineTo(*q)
        if close:
            path.close()
        if fillc is not None:
            self.c.drawPath(path, fill(fillc))
        if width:
            self.c.drawPath(path, ink(width, color, self.seed))

    def curve(self, pts, width=7, color=INK):
        path = skia.Path()
        path.moveTo(*pts[0])
        if len(pts) == 3:
            path.quadTo(*pts[1], *pts[2])
        else:
            path.cubicTo(*pts[1], *pts[2], *pts[3])
        self.c.drawPath(path, ink(width, color, self.seed))

    def oval(self, cx, cy, rx, ry=None, width=7, color=INK, fillc=None):
        r = skia.Rect.MakeLTRB(cx - rx, cy - (ry or rx), cx + rx, cy + (ry or rx))
        if fillc is not None:
            self.c.drawOval(r, fill(fillc))
        if width:
            self.c.drawPath(skia.Path().addOval(r), ink(width, color, self.seed))

    def rect(self, x, y, w, h, r=14, width=7, color=INK, fillc=None):
        rr = skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(x, y, w, h), r, r)
        if fillc is not None:
            self.c.drawRRect(rr, fill(fillc))
        if width:
            self.c.drawPath(skia.Path().addRRect(rr), ink(width, color, self.seed))

    def text(self, s, x, y, size, color=INK, weight="Bold", align="center"):
        f = font(size, weight)
        w = f.measureText(s)
        x -= w / 2 if align == "center" else (w if align == "right" else 0)
        self.c.drawString(s, x, y, f, fill(color))
        return w

    def scaled(self, cx, cy, s):
        return _Scaled(self.c, cx, cy, s)


class _Scaled:
    def __init__(self, c, cx, cy, s):
        self.c, self.v = c, (cx, cy, max(s, 0.001))

    def __enter__(self):
        cx, cy, s = self.v
        self.c.save()
        self.c.translate(cx, cy)
        self.c.scale(s, s)
        self.c.translate(-cx, -cy)

    def __exit__(self, *a):
        self.c.restore()


def wrap(text, size, width, weight="Bold"):
    f, lines, cur = font(size, weight), [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if cur and f.measureText(trial) > width:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + [cur] if cur else lines


def fit(text, size, width, max_lines, weight="Bold", floor=34):
    """Largest size at or below `size` that fits; raises rather than overflowing."""
    while size >= floor:
        lines = wrap(text, size, width, weight)
        if len(lines) <= max_lines and all(font(size, weight).measureText(x) <= width for x in lines):
            return size, lines
        size -= 2
    raise ValueError(f"text does not fit the safe area: {text!r}")


def paper(c):
    c.clear(PAPER)
    p = skia.Paint(Color=0x12244066, StrokeWidth=2)
    for x in range(0, W + 1, 90):
        c.drawLine(x, 0, x, H, p)
    for y in range(0, H + 1, 90):
        c.drawLine(0, y, W, y, p)


# ---------------------------------------------------------------- the host
def _ik(a, b, l1, l2, bend):
    dx, dy = b[0] - a[0], b[1] - a[1]
    d = max(1.0, math.hypot(dx, dy))
    if d > l1 + l2 - 1:
        k = (l1 + l2 - 1) / d
        b = (a[0] + dx * k, a[1] + dy * k)
        dx, dy, d = b[0] - a[0], b[1] - a[1], l1 + l2 - 1
    along = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    h = math.sqrt(max(0, l1 * l1 - along * along))
    return (a[0] + along * dx / d - bend * h * dy / d, a[1] + along * dy / d + bend * h * dx / d), b


def host(pen, x, ground, t, action="talk", face=1, mood="happy", s=1.0):
    """Slender stickman with a marigold scarf. `face` is 1 (looks right) or -1."""
    c = pen.c
    c.save()
    c.translate(x, ground)
    c.scale(face * s, s)
    bob = math.sin(t * 3.1) * 3
    hip, lean, jump = [0, -190 + bob * .4], 4, 0
    feet = [(-34, 0), (38, 0)]
    hands = [(-70, -205 + bob), (78, -215 + bob)]
    if action == "walk":
        ph = t * 7
        feet = [(62 * math.sin(ph), -max(0, 34 * math.cos(ph))), (-62 * math.sin(ph), -max(0, -34 * math.cos(ph)))]
        hands = [(-58 * math.sin(ph) + 6, -222), (58 * math.sin(ph) + 6, -222)]
        hip[1] += abs(math.cos(ph)) * 8 - 6
        lean = 12
    elif action == "point":
        k = pop(t, .15)
        hands[1] = (80 + 92 * k, -220 - 120 * k + math.sin(t * 6) * 5)
        lean = 10
    elif action == "wave":
        hands[1] = (104 + 30 * math.sin(t * 9), -440)
        lean = -2
    elif action == "jump":
        j = abs(math.sin(t * 4.2))
        jump = -80 * j
        hands = [(-112, -400 - 30 * j), (112, -400 - 30 * j)]
        feet = [(-50 - 14 * j, 0), (50 + 14 * j, 0)]
    elif action == "shrug":
        k = ease(t / .3)
        hands = [(-122 * k, -286 - 20 * k), (122 * k, -286 - 20 * k)]
        lean = 0
    elif action == "think":
        hands[1] = (44, -352 + math.sin(t * 4) * 4)
        lean = -4
    elif action == "hold":
        hands = [(92, -270 + bob), (124, -262 + bob)]
    c.translate(0, jump)
    a = math.radians(lean)
    sh = (hip[0] + math.sin(a) * 140, hip[1] - math.cos(a) * 140)
    head = (sh[0] + math.sin(a) * 74 + 4, sh[1] - 74 + math.sin(t * 2.3) * 2)
    if action != "jump":
        c.drawOval(skia.Rect.MakeLTRB(-84, -8, 84, 12), fill(0x18000000))
    for i, f in enumerate(feet):
        knee, f = _ik(hip, f, 100, 102, -1)
        pen.poly([hip, knee, f, (f[0] + 26, f[1])], 9)
    pen.poly([hip, sh], 9)
    for i, h in enumerate(hands):
        elbow, h = _ik((sh[0], sh[1] + 16), h, 88, 88, 1 if i else -1)
        pen.poly([(sh[0], sh[1] + 16), elbow, h], 9)
        pen.oval(h[0], h[1], 9, width=0, fillc=INK)
    pen.oval(head[0], head[1], 58, 60, 8, fillc=WHITE)
    for dx in (-12, 10):
        pen.curve([(head[0] + dx, head[1] - 58), (head[0] + dx + 6, head[1] - 92), (head[0] + dx + 28, head[1] - 88)], 7)
    # scarf
    sw = math.sin(t * 5) * 10
    pen.poly([(sh[0] - 30, sh[1] - 14), (sh[0] + 32, sh[1] - 14), (sh[0] + 28, sh[1] + 14), (sh[0] - 28, sh[1] + 14)],
             5, close=True, fillc=MARIGOLD)
    pen.poly([(sh[0] - 22, sh[1] + 6), (sh[0] - 74 - sw, sh[1] + 38), (sh[0] - 64 - sw, sh[1] + 64), (sh[0] - 8, sh[1] + 16)],
             5, close=True, fillc=MARIGOLD)
    # face
    blink = 0.12 if (t % 3.3) < .12 else 1
    for ex in (8, 32):
        pen.oval(head[0] + ex, head[1] - 8, 6, 11 * blink, 0, fillc=INK)
    talk = abs(math.sin(t * 11)) * abs(math.sin(t * 2.7 + 1))
    mx, my = head[0] + 20, head[1] + 24
    if mood == "wow":
        pen.oval(mx, my + 4, 11, 15, 0, fillc=INK)
        brow = 14
    else:
        pen.c.drawPath(skia.Path().moveTo(mx - 19, my - 3).quadTo(mx, my + 14 + 14 * talk, mx + 19, my - 3).quadTo(mx, my + 5, mx - 19, my - 3), fill(INK))
        brow = 4 if mood == "happy" else -4
    for ex in (6, 32):
        pen.curve([(head[0] + ex - 9, head[1] - 28 - brow), (head[0] + ex, head[1] - 34 - brow), (head[0] + ex + 9, head[1] - 28 - brow)], 5)
    c.restore()


# ---------------------------------------------------------------- props
# Every prop draws in a 1080-wide stage whose ground line is y=0 (up is negative).
def _tree(p, x, s=1.0, color=LEAF, t=0):
    sway = math.sin(t * 1.6 + x) * 5
    p.poly([(x, 0), (x + 2, -120 * s)], 9)
    p.oval(x + sway, -185 * s, 74 * s, 84 * s, 6, fillc=color)


def _sun(p, x, y, t, r=52):
    p.oval(x, y, r, width=6, fillc=MARIGOLD)
    for i in range(8):
        a = i * math.pi / 4 + t * .25
        p.poly([(x + math.cos(a) * (r + 18), y + math.sin(a) * (r + 18)), (x + math.cos(a) * (r + 40), y + math.sin(a) * (r + 40))], 6, MARIGOLD)


def museum(p, t):
    p.rect(370, -40, 680, 40, 4, 7, fillc=SAND)
    p.poly([(380, -330), (710, -470), (1040, -330)], 7, close=True, fillc=BRICK)
    p.rect(400, -330, 620, 290, 4, 7, fillc=WHITE)
    for i in range(5):
        k = pop(t, .1 + i * .09)
        p.rect(430 + i * 126, -40 - 280 * k, 56, 280 * k, 8, 6, fillc=SAND)
    p.oval(710, -384, 26, width=6, fillc=MARIGOLD)


def garden(p, t):
    _sun(p, 900, -480, t)
    _tree(p, 460, 1.25, LEAF, t)
    _tree(p, 990, 1.0, 0xFF7DB88F, t)
    for i in range(7):
        x, k = 540 + i * 64, pop(t, .1 + i * .1)
        with p.scaled(x, 0, k):
            sway = math.sin(t * 2 + i) * 8
            p.curve([(x, 0), (x + 4, -60), (x + sway, -120)], 7, LEAF)
            for a in range(5):
                an = a * 1.257 + .3
                p.oval(x + sway + 19 * math.cos(an), -132 + 19 * math.sin(an), 15, width=4, fillc=(BRICK, MARIGOLD, 0xFFF48FB1)[i % 3])
            p.oval(x + sway, -132, 9, width=0, fillc=WHITE)


def concert(p, t):
    for i, x in enumerate((420, 600, 800, 990)):
        a = math.sin(t * 1.8 + i * 1.3) * 90
        path = skia.Path().moveTo(x, -500).lineTo(x + a - 90, -70).lineTo(x + a + 90, -70).close()
        p.c.drawPath(path, fill((0x44FFB000, 0x44E4432D, 0x442456E6, 0x441E8A5A)[i]))
        p.rect(x - 24, -530, 48, 36, 8, 6, fillc=INK)
    p.poly([(370, -512), (1050, -512)], 8)
    p.rect(370, -70, 680, 70, 6, 7, fillc=INK)
    beat = abs(math.sin(t * 6))
    p.poly([(700, -70), (700, -230)], 7)
    p.oval(700, -244, 17, 23, 5, fillc=GREY)
    for i, x in enumerate((430, 960)):
        p.rect(x - 46, -240, 92, 170, 10, 7, fillc=WHITE)
        p.oval(x, -128, 28 + 5 * beat, width=7, fillc=INK)
        p.oval(x, -198, 14, width=6)
    for i in range(3):
        y = -300 - ((t * 90 + i * 70) % 190)
        x = 560 + i * 130 + math.sin(t * 3 + i) * 14
        p.oval(x, y, 13, 10, 0, fillc=INK)
        p.poly([(x + 12, y), (x + 12, y - 48), (x + 34, y - 38)], 6)


def wallet(p, t):
    p.rect(520, -260, 420, 260, 34, 8, fillc=0xFF9C6B45)
    for i in range(3):
        k = ease((t - .2 - i * .18) / .4)
        y = -270 - k * (70 + i * 46)
        p.rect(570 + i * 18, y, 300, 130, 10, 6, fillc=(0xFFBFE0CB, 0xFFF7D98B, 0xFFE9C6C0)[i])
        p.text("₹", 720 + i * 18, y + 60, 56)
    p.rect(520, -230, 420, 230, 34, 8, fillc=0xFF9C6B45)
    p.rect(830, -150, 130, 74, 24, 7, fillc=MARIGOLD)
    p.oval(872, -113, 13, width=6, fillc=WHITE)


def clock(p, t):
    p.oval(730, -290, 215, width=9, fillc=WHITE)
    for i in range(12):
        a = i * math.pi / 6
        p.poly([(730 + 178 * math.sin(a), -290 - 178 * math.cos(a)), (730 + 196 * math.sin(a), -290 - 196 * math.cos(a))], 7)
    a, b = t * 1.6, t * .3 + 2
    p.poly([(730, -290), (730 + 142 * math.sin(a), -290 - 142 * math.cos(a))], 8, BRICK)
    p.poly([(730, -290), (730 + 96 * math.sin(b), -290 - 96 * math.cos(b))], 11)
    p.oval(730, -290, 13, width=0, fillc=INK)


def calendar(p, t, big="", small=""):
    p.rect(500, -470, 460, 440, 26, 8, fillc=WHITE)
    p.rect(500, -470, 460, 110, 26, 8, fillc=BRICK)
    for x in (610, 850):
        p.poly([(x, -505), (x, -440)], 11)
    if small:
        p.text(small, 730, -392, 58, WHITE)
    if big:
        with p.scaled(730, -210, pop(t, .15)):
            p.text(big, 730, -140, 190)
    else:
        for i in range(12):
            k = pop(t, .05 * i)
            with p.scaled(560 + (i % 4) * 112, -300 + (i // 4) * 96, k):
                p.rect(528 + (i % 4) * 112, -330 + (i // 4) * 96, 64, 60, 10, 5, fillc=MARIGOLD if i in (6, 7) else SAND)


def road(p, t):
    p.poly([(560, 0), (690, -330), (770, -330), (1060, 0)], 7, close=True, fillc=0xFFDADADF)
    for i in range(5):
        k = ((i / 5 + t * .35) % 1) ** 1.8
        y = -330 + 330 * k
        p.poly([(730 + 80 * k, y), (732 + 88 * k, min(0, y + 34 * k + 6))], 4 + 9 * k, WHITE)
    p.rect(430, -430, 96, 250, 24, 8, fillc=INK)
    p.poly([(478, -180), (478, 0)], 10)
    on = int(t * 1.2) % 3
    for i, col in enumerate((BRICK, MARIGOLD, LEAF)):
        p.oval(478, -385 + i * 78, 28, width=0, fillc=col if i == on else 0xFF55555C)


def checklist(p, t):
    p.rect(480, -490, 480, 480, 24, 8, fillc=WHITE)
    p.rect(630, -520, 180, 56, 18, 7, fillc=MARIGOLD)
    for i in range(4):
        y = -390 + i * 98
        p.rect(526, y - 28, 56, 56, 12, 6)
        p.poly([(620, y), (620 + (270, 210, 250, 180)[i], y)], 9, GREY)
        k = ease((t - .3 - i * .35) / .25)
        if k > 0:
            p.poly([(536, y), (552, y + 16), (552 + 36 * k, y + 16 - 48 * k)], 10, LEAF)


def phone(p, t):
    p.rect(610, -500, 260, 500, 40, 9, fillc=INK)
    p.rect(628, -470, 224, 430, 20, 0, fillc=SKY)
    p.oval(740, -20, 9, width=0, fillc=GREY)
    for i, col in enumerate((LEAF, MARIGOLD, BRICK)):
        k = pop(t, .2 + i * .3)
        y = -430 + i * 120
        with p.scaled(740, y + 45, k):
            p.rect(646, y, 188, 92, 16, 5, fillc=WHITE)
            p.oval(680, y + 46, 18, width=0, fillc=col)
            p.poly([(712, y + 34), (812, y + 34)], 7, GREY)
            p.poly([(712, y + 60), (780, y + 60)], 7, GREY)


def document(p, t):
    with p.scaled(720, -250, pop(t, .05)):
        p.rect(540, -490, 370, 480, 18, 8, fillc=WHITE)
        p.rect(576, -450, 100, 110, 12, 6, fillc=SAND)
        p.oval(626, -412, 20, width=5, fillc=WHITE)
        p.poly([(712, -430), (866, -430)], 9, GREY)
        p.poly([(712, -384), (826, -384)], 9, GREY)
        for i in range(4):
            p.poly([(580, -290 + i * 56), (580 + (280, 220, 260, 150)[i], -290 + i * 56)], 8, GREY)
    k = pop(t, .7, .25)
    with p.scaled(880, -90, k):
        p.oval(880, -90, 74, width=9, color=BRICK, fillc=0x22E4432D)
        p.poly([(846, -90), (870, -64), (918, -120)], 13, BRICK)


def bus(p, t):
    x = 400 + 40 * ease(t / 1.2)
    bob = 3 * math.sin(t * 9)
    p.rect(x, -330 + bob, 560, 270, 34, 8, fillc=LEAF)
    for i in range(4):
        p.rect(x + 34 + i * 108, -292 + bob, 88, 96, 12, 6, fillc=SKY)
    p.rect(x + 470, -292 + bob, 66, 200, 10, 6, fillc=SKY)
    p.rect(x, -160 + bob, 460, 26, 4, 0, fillc=MARIGOLD)
    for cx in (x + 120, x + 430):
        p.oval(cx, -44, 46, width=9, fillc=INK)
        p.oval(cx, -44, 17, width=0, fillc=GREY)


def weather(p, t):
    _sun(p, 860, -440, t, 60)
    for i, (x, y) in enumerate(((640, -360), (800, -300))):
        dx = 24 * math.sin(t * .8 + i * 2)
        for ox, oy, r in ((-70, 10, 48), (0, -22, 66), (72, 8, 52)):
            p.oval(x + ox + dx, y + oy, r, width=6, fillc=WHITE)
        p.rect(x - 112 + dx, y + 8, 228, 52, 26, 0, fillc=WHITE)
    for i in range(3):
        y = -170 + i * 52
        p.curve([(430, y), (600, y - 26 + 14 * math.sin(t * 2 + i)), (790, y + 26), (1000, y)], 7, GREY)


def railway(p, t):
    """Dhuri Junction: a train rolls in and stops at the platform."""
    p.poly([(300, -8), (1080, -8)], 8)
    p.poly([(300, -34), (1080, -34)], 8)
    for i in range(14):
        x = 320 + i * 56
        p.poly([(x, -2), (x + 22, -40)], 6, GREY)
    p.rect(560, -500, 430, 78, 16, 7, fillc=WHITE)
    p.text("DHURI JN", 775, -443, 50)
    p.poly([(775, -422), (775, -330)], 8)
    x = 400 + 700 * (1 - ease(t / 1.5))
    bob = 2.5 * math.sin(t * 13) * (1 - ease(t / 1.5))
    p.rect(x, -300 + bob, 610, 245, 30, 8, fillc=COBALT)
    p.rect(x, -178 + bob, 610, 26, 0, 0, fillc=MARIGOLD)
    for i in range(5):
        p.rect(x + 40 + i * 104, -264 + bob, 76, 72, 10, 6, fillc=SKY)
    p.rect(x - 64, -236 + bob, 74, 182, 26, 7, fillc=BRICK)
    for cx in (x + 70, x + 210, x + 410, x + 550):
        p.oval(cx, -52, 32, width=8, fillc=INK)
        p.oval(cx, -52, 11, width=0, fillc=GREY)
    for k in range(3):
        y = -330 - ((t * 50 + k * 40) % 120)
        p.oval(x - 40 + math.sin(t * 3 + k) * 14, y, 22 + k * 9, width=5, fillc=WHITE)


def punjab_map(p, t):
    """A stylised Punjab with a pin dropped on Dhuri."""
    pts = [(560, -520), (700, -545), (820, -490), (905, -395), (975, -310), (940, -205), (850, -140), (745, -70), (620, -58),
           (535, -125), (470, -215), (432, -318), (478, -420)]
    p.poly(pts, 8, close=True, fillc=SAND)
    for k, (x, y) in enumerate(((700, -420), (790, -300), (560, -300), (700, -150))):
        p.oval(x, y, 7, width=0, fillc=GREY)
    k = pop(t, .15, .5)
    bounce = abs(math.sin(t * 3)) * 10
    with p.scaled(640, -214, k):
        p.poly([(640, -214), (604, -300 - bounce), (676, -300 - bounce)], 7, close=True, fillc=BRICK)
        p.oval(640, -318 - bounce, 44, width=7, fillc=BRICK)
        p.oval(640, -318 - bounce, 15, width=0, fillc=WHITE)
    p.text("Dhuri", 640, -164, 52)
    p.text("PUNJAB", 760, -560, 40, GREY, "SemiBold")


def bonfire(p, t):
    """Lohri."""
    p.poly([(500, -16), (790, -76)], 18, 0xFF7A4B2A)
    p.poly([(790, -16), (500, -76)], 18, 0xFF7A4B2A)
    for i, (dx, h, col) in enumerate(((0, 330, BRICK), (-72, 230, MARIGOLD), (74, 250, MARIGOLD), (0, 200, 0xFFFFE08A))):
        f = math.sin(t * 9 + i * 2) * 20
        c = 645 + dx
        p.poly([(c - 80, -70), (c - 56, -h * .5), (c + f * .3, -h - f), (c + 56, -h * .55), (c + 80, -70)], 6, close=True, fillc=col)
    for i in range(7):
        ph = (t * .7 + i * .21) % 1
        p.oval(560 + i * 24 + math.sin(t * 4 + i) * 18, -300 - ph * 330, 5 * (1 - ph) + 2, width=0, fillc=MARIGOLD)
    for i, (x, y) in enumerate(((900, -30), (960, -48), (1010, -22), (930, -90), (990, -84))):
        k = pop(t, .3 + i * .1)
        with p.scaled(x, y, k):
            p.oval(x, y, 20, 15, 4, fillc=WHITE if i % 2 else SAND)


def fields(p, t):
    """Wheat in the sun: the Malwa harvest."""
    _sun(p, 880, -500, t)
    p.rect(330, -170, 750, 170, 0, 0, fillc=0xFFF3D98B)
    for row in range(3):
        for i in range(14):
            x, y = 350 + i * 52 + row * 17, -18 - row * 56
            sw = math.sin(t * 2 + i + row) * 7
            p.poly([(x, y), (x + sw, y - 150)], 6, 0xFF9C7B1E)
            for g in range(4):
                p.oval(x + sw * (1 - g * .08) + (-9 if g % 2 else 9), y - 168 + g * -22, 9, 17, 3, fillc=MARIGOLD)
    p.poly([(330, -170), (1080, -170)], 6)


def palette(p, t):
    """Manjit Bawa: an easel and a painter's palette."""
    p.poly([(640, -330), (560, 0)], 9)
    p.poly([(780, -330), (870, 0)], 9)
    p.poly([(710, -330), (710, 0)], 9)
    p.rect(500, -540, 420, 320, 10, 8, fillc=WHITE)
    for i, draw_it in enumerate((lambda: p.oval(640, -400, 62, width=7, fillc=COBALT),
                                 lambda: p.curve([(560, -300), (700, -380), (830, -290)], 9, BRICK),
                                 lambda: p.poly([(760, -500), (860, -440), (800, -380)], 7, close=True, fillc=MARIGOLD))):
        with p.scaled(710, -380, pop(t, .15 + i * .22)):
            draw_it()
    p.oval(990, -170, 96, 70, 8, fillc=SAND)
    for i, col in enumerate((BRICK, COBALT, LEAF, MARIGOLD)):
        p.oval(950 + (i % 2) * 52 - 20, -190 + (i // 2) * 44, 13, width=0, fillc=col)


def clapper(p, t):
    """Punjabi cinema."""
    p.rect(520, -330, 430, 270, 14, 8, fillc=INK)
    p.text("TAKE 1", 735, -170, 62, WHITE)
    p.text("PUNJABI FILM", 735, -112, 34, MARIGOLD, "SemiBold")
    ang = -26 * (1 - ease((t - .25) / .25)) if t > .25 else -26
    p.c.save()
    p.c.translate(520, -330)
    p.c.rotate(ang)
    p.rect(0, -76, 430, 76, 10, 8, fillc=WHITE)
    for i in range(5):
        p.poly([(30 + i * 90, 0), (80 + i * 90, -76)], 22, INK)
    p.c.restore()


def phulkari(p, t):
    """Phulkari embroidery: flowers on cloth."""
    p.rect(420, -470, 590, 420, 18, 8, fillc=BRICK)
    p.rect(442, -448, 546, 376, 10, 5, color=MARIGOLD)
    for r in range(3):
        for c in range(4):
            cx, cy = 505 + c * 135 + 40, -392 + r * 120 + 40
            k = pop(t, .1 + (r * 4 + c) * .05)
            with p.scaled(cx, cy, k):
                for a in range(6):
                    ang = a * math.pi / 3
                    p.oval(cx + math.cos(ang) * 26, cy + math.sin(ang) * 26, 16, 16, 0, fillc=(MARIGOLD, WHITE)[(r + c) % 2])
                p.oval(cx, cy, 13, width=0, fillc=LEAF)


def dhol(p, t):
    """Bhangra and giddha."""
    p.rect(450, -310, 430, 230, 70, 8, fillc=0xFFB2742E)
    p.oval(450, -195, 32, 115, 8, fillc=SAND)
    p.oval(880, -195, 32, 115, 8, fillc=SAND)
    for i in range(7):
        p.poly([(500 + i * 56, -304), (528 + i * 56, -86)], 5, BRICK)
    hit = abs(math.sin(t * 7))
    p.poly([(980, -470 + hit * 90), (888, -240)], 13)
    p.poly([(520, -480 + (1 - hit) * 90), (580, -310)], 13)
    for i in range(3):
        a = (t * 1.4 + i * .33) % 1
        p.curve([(930 + a * 70, -300 - a * 20 - i * 30), (950 + a * 80, -330 - i * 30), (930 + a * 70, -360 - i * 30)], 5, MARIGOLD)


def old_new(p, t):
    """Pehle and ab."""
    p.rect(340, -400, 330, 400, 0, 7, fillc=0xFFD9C29A)
    p.poly([(340, -400), (505, -500), (670, -400)], 7, close=True, fillc=0xFFB89868)
    for i in range(3):
        p.rect(378 + i * 96, -330, 56, 90, 28, 6, fillc=0xFFF5E9CC)
    p.text("PEHLE", 505, -140, 56)
    k = ease((t - .35) / .45)
    p.poly([(684, -250), (684 + 56 * k, -250)], 10, BRICK)
    if k > .6:
        p.poly([(716, -280), (744, -250), (716, -220)], 10, BRICK)
    with p.scaled(880, -260, .6 + .4 * pop(t, .5)):
        p.rect(750, -540, 260, 540, 6, 7, fillc=SKY)
        for r in range(5):
            for c in range(3):
                p.rect(776 + c * 76, -510 + r * 76, 50, 50, 6, 5, fillc=WHITE)
        p.rect(750, -130, 260, 130, 0, 7, fillc=WHITE)
        p.text("AB", 880, -50, 58, BRICK)


def scroll(p, t):
    """History."""
    p.rect(480, -470, 470, 390, 12, 8, fillc=SAND)
    for y in (-470, -80):
        p.oval(715, y, 245, 22, 8, fillc=0xFFD9B66A)
    for i in range(5):
        w = 360 * ease((t - .1 - i * .18) / .5)
        p.poly([(520, -405 + i * 60), (520 + w - (i % 2) * 70, -405 + i * 60)], 7, GREY)
    with p.scaled(880, -150, pop(t, 1.0)):
        p.oval(880, -150, 46, width=7, fillc=BRICK)
        star = [(880 + (58 if i % 2 == 0 else 24) * math.sin(i * math.pi / 5) * .7, -150 - (58 if i % 2 == 0 else 24) * math.cos(i * math.pi / 5) * .7) for i in range(10)]
        p.poly(star, 0, close=True, fillc=WHITE)



def mark(pen, size):
    """Sector grid with the host's face in the middle sector."""
    c = pen.c
    c.save()
    c.scale(size / 1000, size / 1000)
    cols = (COBALT, PAPER, BRICK, PAPER, None, PAPER, LEAF, PAPER, COBALT)
    for i, col in enumerate(cols):
        if col is not None:
            pen.rect(165 + (i % 3) * 232, 165 + (i // 3) * 232, 206, 206, 46, 14, fillc=col)
    for dx in (-26, 24):
        pen.curve([(500 + dx, 334), (512 + dx, 262), (560 + dx, 268)], 18)
    pen.oval(500, 500, 168, 172, 18, fillc=WHITE)
    for x in (452, 540):
        pen.oval(x, 476, 17, 30, 0, fillc=INK)
        pen.curve([(x - 26, 414), (x, 394), (x + 26, 414)], 13)
    c.drawPath(skia.Path().moveTo(424, 552).quadTo(498, 650, 572, 552).quadTo(498, 588, 424, 552), fill(INK))
    c.restore()



PROPS = {f.__name__: f for f in (museum, garden, concert, wallet, clock, calendar, road, checklist, phone, document, bus, weather,
                                 railway, punjab_map, bonfire, fields, palette, clapper, phulkari, dhol, old_new, scroll)}
