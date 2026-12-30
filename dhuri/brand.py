"""Profile picture, page cover and brand sheet."""
import skia

from . import draw as d


def _save(s, path):
    s.makeImageSnapshot().save(str(path), skia.kPNG)


def build(out):
    out.mkdir(parents=True, exist_ok=True)
    s = skia.Surface(1080, 1080)
    with s as c:
        c.clear(d.MARIGOLD)
        d.mark(d.Pen(c, 4), 1080)
    _save(s, out / "profile.png")
    s = skia.Surface(1640, 624)
    with s as c:
        pen = d.Pen(c, 4)
        c.clear(d.MARIGOLD)
        pen.rect(0, 520, 1640, 120, 0, 0, fillc=d.PAPER)
        pen.text("Update24", 430, 250, 124, align="left")
        pen.text("Dhuri", 430, 372, 124, align="left")
        pen.text("Dhuri ki apni khabar", 434, 440, 40, weight="SemiBold", align="left")
        c.save()
        c.translate(1010, 520)
        c.scale(.52, .52)
        d.punjab_map(pen, 3)
        c.restore()
        pen.poly([(0, 522), (1640, 522)], 7)
        d.host(pen, 290, 520, 1.1, "wave", 1, "happy", .84)
    _save(s, out / "facebook-cover.png")
    s = skia.Surface(1600, 1000)
    with s as c:
        c.clear(d.PAPER)
        pen = d.Pen(c, 4)
        c.save()
        c.translate(70, 60)
        d.mark(pen, 420)
        c.restore()
        pen.text("Update24 Dhuri", 540, 230, 90, align="left")
        pen.text("Poppins Bold for headlines, SemiBold for captions", 544, 310, 40, d.GREY, "SemiBold", "left")
        for i, (name, col) in enumerate((("Ink", d.INK), ("Paper", d.PAPER), ("Marigold", d.MARIGOLD), ("Brick", d.BRICK), ("Leaf", d.LEAF), ("Cobalt", d.COBALT))):
            pen.rect(90 + i * 240, 560, 210, 150, 24, 6, fillc=col)
            pen.text(name, 90 + i * 240, 770, 38, weight="SemiBold", align="left")
            pen.text(f"#{col & 0xFFFFFF:06X}", 90 + i * 240, 820, 32, d.GREY, "SemiBold", "left")
    _save(s, out / "brand-sheet.png")
