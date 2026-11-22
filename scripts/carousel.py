"""Render a 5-slide 4:5 (1080x1350) editorial carousel for the relationship niche.

Palette: warm cream / terracotta / charcoal. Serif headlines, sans body.
Output: jobs/<id>/carousel/slide_01..05.png
"""
import argparse, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import job_dir, run, save_json, tool

W, H = 1080, 1350
PAD = 90

CREAM   = "#FAF7F0"
CREAM_D = "#F0E6DA"
TERR    = "#C9614A"
TERR_D  = "#A94E38"
CHAR    = "#242424"
CHAR_SOFT = "#5A5A5A"
WHITE   = "#FFFFFF"

FONT_SERIF_BOLD = [
    r"C:\Windows\Fonts\timesbd.ttf", r"C:\Windows\Fonts\times.ttf",
    r"C:\Windows\Fonts\Georgia.ttf", r"C:\Windows\Fonts\georgiab.ttf",
]
FONT_SANS_BOLD = [
    r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\calibrib.ttf", r"C:\Windows\Fonts\calibri.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
]


def load_font(paths, size):
    for p in paths:
        try:
            from PIL import ImageFont
            return ImageFont.truetype(p, size)
        except Exception:
            continue
    from PIL import ImageFont
    return ImageFont.load_default()


def text_size(draw, text, font):
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=1)
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def wrap(draw, text, font, max_w):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if text_size(draw, t, font)[0] <= max_w or not cur:
            cur = t
        else:
            lines.append(cur); cur = w
    if cur:
        lines.append(cur)
    return lines


def rect(draw, x, y, w, h, fill, radius=0):
    if radius:
        draw.rounded_rectangle([x, y, x + w, y + h], radius=radius, fill=fill)
    else:
        draw.rectangle([x, y, x + w, y + h], fill=fill)


def base(draw, fill=CREAM):
    rect(draw, 0, 0, W, H, fill)


def chip(draw, x, y, label, fill=TERR):
    f = load_font(FONT_SANS_BOLD, 34)
    tw, th = text_size(draw, label, f)
    pad = 22
    rect(draw, x, y, tw + pad * 2, th + 20, fill, radius=14)
    draw.text((x + pad, y + 10), label, font=f, fill=WHITE)


def line(draw, x, y, w, color=TERR, h=6):
    rect(draw, x, y, w, h, color)


def save(img, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(path), "PNG", optimize=True)


def slide_cover(draw, headline, sub):
    base(draw)
    # accent band left
    rect(draw, 0, 0, 30, H, TERR)
    serif = load_font(FONT_SERIF_BOLD, 96)
    sans = load_font(FONT_SANS_BOLD, 40)
    lines = wrap(draw, headline, serif, W - 2 * PAD)
    y = 260
    for ln in lines:
        tw, th = text_size(draw, ln, serif)
        draw.text(((W - tw) // 2, y), ln, font=serif, fill=CHAR)
        y += th + 18
    y += 40
    for ln in wrap(draw, sub, sans, W - 2 * PAD):
        tw, th = text_size(draw, ln, sans)
        draw.text(((W - tw) // 2, y), ln, font=sans, fill=CHAR_SOFT)
        y += th + 10
    # swipe cue
    arr = load_font(FONT_SANS_BOLD, 44)
    draw.text((W - PAD - 120, H - PAD - 110), "SWIPES", font=arr, fill=TERR)
    # arrow
    draw.polygon([(W - PAD - 60, H - PAD - 40), (W - PAD - 100, H - PAD - 40),
                  (W - PAD - 80, H - PAD - 10)], fill=TERR)


def slide_section(draw, tag, title, body, accent=TERR):
    base(draw, CREAM_D)
    chip(draw, PAD, 150, tag)
    serif = load_font(FONT_SERIF_BOLD, 80)
    sans = load_font(FONT_SANS_BOLD, 36)
    y = 300
    for ln in wrap(draw, title, serif, W - 2 * PAD):
        tw, th = text_size(draw, ln, serif)
        draw.text((PAD, y), ln, font=serif, fill=CHAR)
        y += th + 16
    y += 44
    rect(draw, PAD, y, 4, 64, TERR)
    y += 22
    for ln in wrap(draw, body, sans, W - 2 * PAD):
        tw, th = text_size(draw, ln, sans)
        draw.text((PAD + 30, y), ln, font=sans, fill=CHAR_SOFT)
        y += th + 14


def slide_script(draw, tag, script, label="Say this:"):
    base(draw)
    chip(draw, PAD, 150, tag)
    sans = load_font(FONT_SANS_BOLD, 38)
    serif_i = load_font(FONT_SERIF_BOLD, 62)
    # quote box
    qw, qh = W - 2 * PAD, 520
    qx, qy = PAD, 420
    rect(draw, qx, qy, qw, qh, CREAM_D, radius=24)
    rect(draw, qx, qy, 12, qh, TERR)
    ly = qy + 50
    draw.text((qx + 60, ly), label, font=sans, fill=TERR_D)
    ly += 90
    for ln in wrap(draw, script, serif_i, qw - 120):
        tw, th = text_size(draw, ln, serif_i)
        draw.text((qx + 60, ly), ln, font=serif_i, fill=CHAR)
        ly += th + 26


def slide_cta(draw, takeaway):
    base(draw, CREAM)
    rect(draw, 0, 0, 30, H, TERR)
    serif = load_font(FONT_SERIF_BOLD, 88)
    sans = load_font(FONT_SANS_BOLD, 40)
    y = 420
    for ln in wrap(draw, takeaway, serif, W - 2 * PAD):
        tw, th = text_size(draw, ln, serif)
        draw.text(((W - tw) // 2, y), ln, font=serif, fill=CHAR)
        y += th + 22
    y += 60
    for ln in wrap(draw, "Save this for when you need the reminder.", sans, W - 2 * PAD):
        tw, th = text_size(draw, ln, sans)
        draw.text(((W - tw) // 2, y), ln, font=sans, fill=TERR_D)
        y += th + 14


def build(slug, out, data):
    d = Path(out); d.mkdir(parents=True, exist_ok=True)
    head = data.get("headline", slug.replace("-", " ").title())
    sub = data.get("sub", "What your nervous system already knows.")
    pattern_title = data.get("pattern_title", "The loop you keep repeating.")
    pattern_body = data.get("pattern_body", "You chase availability and read silence as a sign to try harder. Your body isn't broken, it's pattern-matching an old wound.")
    psych_title = data.get("psych_title", "Why it feels like chemistry.")
    psych_body = data.get("psych_body", "Intensity is not intimacy. Butterflies are often your nervous system recognizing a familiar dysregulation, not a green flag.")
    shift_title = data.get("shift_title", "The boundary script.")
    shift_script = data.get("shift_script", "\"I need to slow this down. I'll reach out when I feel grounded.\"")
    shift_label = data.get("shift_label", "Say this:")
    takeaway = data.get("takeaway", "You don't have to earn love by abandoning yourself.")

    img = __import__("PIL.Image", fromlist=["Image"]).new
    from PIL import Image, ImageDraw

    s1 = Image.new("RGB", (W, H), CREAM)
    slide_cover(ImageDraw.Draw(s1), head, sub)
    save(s1, d / "slide_01.png")

    s2 = Image.new("RGB", (W, H), CREAM_D)
    slide_section(ImageDraw.Draw(s2), "THE PATTERN", pattern_title, pattern_body)
    save(s2, d / "slide_02.png")

    s3 = Image.new("RGB", (W, H), CREAM_D)
    slide_section(ImageDraw.Draw(s3), "THE PSYCHOLOGY", psych_title, psych_body, accent=TERR)
    save(s3, d / "slide_03.png")

    s4 = Image.new("RGB", (W, H), CREAM)
    slide_script(ImageDraw.Draw(s4), "THE SHIFT", shift_script, shift_label)
    save(s4, d / "slide_04.png")

    s5 = Image.new("RGB", (W, H), CREAM)
    slide_cta(ImageDraw.Draw(s5), takeaway)
    save(s5, d / "slide_05.png")

    save_json(d / "meta.json", {"slides": 5, "size": [W, H], "slug": slug, "data": data})
    print(f"carousel -> {d}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job"); ap.add_argument("--slug", required=True)
    ap.add_argument("--headline"); ap.add_argument("--sub")
    ap.add_argument("--pattern-title"); ap.add_argument("--pattern-body")
    ap.add_argument("--psych-title"); ap.add_argument("--psych-body")
    ap.add_argument("--shift-title"); ap.add_argument("--shift-script"); ap.add_argument("--shift-label")
    ap.add_argument("--takeaway")
    a = ap.parse_args()
    d = job_dir(a.job)
    data = {
        "headline": a.headline, "sub": a.sub,
        "pattern_title": a.pattern_title, "pattern_body": a.pattern_body,
        "psych_title": a.psych_title, "psych_body": a.psych_body,
        "shift_title": a.shift_title, "shift_script": a.shift_script,
        "shift_label": a.shift_label, "takeaway": a.takeaway,
    }
    build(a.slug, d / "carousel", data)


if __name__ == "__main__":
    main()
