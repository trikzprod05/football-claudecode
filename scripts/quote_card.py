"""Render a minimalist 4:5 (1080x1350) quote card for Instagram Stories reshares.

Single shareable one-liner (< 20 words) on warm cream with terracotta accent.
Output: jobs/<id>/quote_card_4x5.png
"""
import argparse, sys, textwrap
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import job_dir, save_json

W, H = 1080, 1350
PAD = 110

CREAM  = "#FAF7F0"
TERR   = "#C9614A"
CHAR   = "#242424"
CHAR_S = "#666666"

FONT_SERIF = [r"C:\Windows\Fonts\timesbd.ttf", r"C:\Windows\Fonts\times.ttf",
              r"C:\Windows\Fonts\georgiab.ttf", r"C:\Windows\Fonts\Georgia.ttf"]
FONT_SANS  = [r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\arial.ttf",
              r"C:\Windows\Fonts\calibri.ttf"]


def load_font(paths, size):
    from PIL import ImageFont
    for p in paths:
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            continue
    return ImageFont.load_default()


def ts(draw, text, font):
    b = draw.textbbox((0, 0), text, font=font)
    return b[2] - b[0], b[3] - b[1]


def wrap(draw, text, font, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if ts(draw, t, font)[0] <= max_w or not cur:
            cur = t
        else:
            lines.append(cur); cur = w
    if cur:
        lines.append(cur)
    return lines


def build(slug, out, data):
    from PIL import Image, ImageDraw
    d = Path(out); d.mkdir(parents=True, exist_ok=True)
    quote = data.get("quote", "You are allowed to want peace more than you want to be understood.")
    author = data.get("author", "")

    img = Image.new("RGB", (W, H), CREAM)
    draw = ImageDraw.Draw(img)
    # thin accent frame
    draw.rectangle([40, 40, W - 40, H - 40], outline=TERR, width=3)
    draw.rectangle([52, H - 104, W - 52, H - 92], fill=TERR)

    serif = load_font(FONT_SERIF, 70)
    sans = load_font(FONT_SANS, 30)

    max_w = W - 2 * PAD
    lines = wrap(draw, quote, serif, max_w)
    # scale down font if too many lines / too tall
    while len(lines) > 5 and serif.size > 40:
        serif = load_font(FONT_SERIF, serif.size - 4)
        lines = wrap(draw, quote, serif, max_w)

    th = sum(ts(draw, ln, serif)[1] for ln in lines) + (len(lines) - 1) * 24
    y = (H - th) // 2 - 60
    for ln in lines:
        tw, hh = ts(draw, ln, serif)
        draw.text(((W - tw) // 2, y), ln, font=serif, fill=CHAR)
        y += hh + 24

    if author:
        ay = y + 40
        draw.text(((W - ts(draw, author, sans)[0]) // 2, ay), author, font=sans, fill=CHAR_S)

    img.save(str(d / "quote_card_4x5.png"), "PNG", optimize=True)
    save_json(d / "quote_meta.json", {"quote": quote, "author": author, "size": [W, H], "slug": slug})
    print(f"quote card -> {d / 'quote_card_4x5.png'}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job"); ap.add_argument("--slug", required=True)
    ap.add_argument("--quote", required=True)
    ap.add_argument("--author", default="")
    a = ap.parse_args()
    d = job_dir(a.job)
    build(a.slug, d / "quote_card", {"quote": a.quote, "author": a.author})


if __name__ == "__main__":
    main()
