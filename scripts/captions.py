"""Generate captions.md + metadata for a content package.

Reel caption: 2-line relatable hook + 1 question + 5 hashtags.
Carousel caption: micro-story expanding on Slide 1 + send-to-friend CTA.
"""
import argparse, sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import job_dir, save_json

REEL_HASHTAGS = ["#datingadvice", "#relationshipgoals", "#attachmentstyle", "#greenflags", "#healingafterheartbreak"]
CAROUSEL_HASHTAGS = ["#relationships", "#datingtips", "#psychology", "#selflove", "#boundaries"]


def hook_line(headline):
    h = headline.strip()
    if not h.endswith((".", "!", "?")):
        h += "."
    return h


def build(slug, out, data):
    d = Path(out); d.mkdir(parents=True, exist_ok=True)
    headline = data.get("headline", slug.replace("-", " ").title())
    takeaway = data.get("takeaway", "You don't have to earn love by abandoning yourself.")
    shift_script = data.get("shift_script", "")
    topic = data.get("topic", slug.replace("-", " "))

    reel = (
        f"{hook_line(headline)}\n\n"
        f"{{comment_prompt}}\n\n"
        + " ".join(REEL_HASHTAGS)
    )
    # placeholder comment prompt the user fills; keep a default question
    reel = reel.replace("{comment_prompt}", f"Which one hit closest to home? Tell me in the comments.")

    carousel = (
        f"{headline}\n\n"
        f"{takeaway}\n\n"
        "Send this to the friend who needs to hear it today. "
        "Save this carousel and come back to it whenever you're doubting yourself.\n\n"
        + " ".join(CAROUSEL_HASHTAGS)
    )

    story = (
        f"{headline}\n\n"
        f"{takeaway}\n\n"
        "DM this to your best friend. \u2764\ufe0f"
    )

    captions = f"""# Captions — {slug}

## Reel / Short (9:16)
{reel}

## Carousel (4:5)
{carousel}

## Story / Quote Card
{story}

## Hashtags (Reel)
{' '.join(REEL_HASHTAGS)}

## Hashtags (Carousel)
{' '.join(CAROUSEL_HASHTAGS)}
"""
    (d / "captions.md").write_text(captions, encoding="utf-8")
    save_json(d / "captions.json", {"reel": reel, "carousel": carousel, "story": story,
                                    "hashtags_reel": REEL_HASHTAGS, "hashtags_carousel": CAROUSEL_HASHTAGS})
    print(f"captions -> {d / 'captions.md'}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job"); ap.add_argument("--slug", required=True)
    ap.add_argument("--headline"); ap.add_argument("--takeaway"); ap.add_argument("--shift-script"); ap.add_argument("--topic")
    a = ap.parse_args()
    d = job_dir(a.job)
    build(a.slug, d / "captions", {
        "headline": a.headline, "takeaway": a.takeaway, "shift_script": a.shift_script, "topic": a.topic
    })


if __name__ == "__main__":
    main()
