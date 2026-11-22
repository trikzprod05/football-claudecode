"""Relationship & Psychology Content Factory CLI.

Pipeline (matches the football app): topic/url -> find video -> cut moments -> clip
-> build relationship package (reel + carousel + quote card + captions).
"""
import argparse, json, re, shutil, subprocess, sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, job_dir, run, tool, ytdlp_base, is_url, load_json, save_json
from carousel import main as carousel_main
from quote_card import main as quote_main
from captions import main as captions_main

OUTPUT = ROOT / "output"


def slugify(topic):
    s = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")
    return s or "topic"


def distill(topic):
    """Step 1: 1 core insight, 3 supporting points, 1 closing quote."""
    t = topic.strip()
    return {
        "headline": f"Why {t} keeps happening to you",
        "sub": "Your nervous system knows before your mind does.",
        "pattern_title": f"The {t} loop you keep repeating",
        "pattern_body": f"You keep choosing the same dynamic and calling it chemistry. Your body is pattern-matching an old wound, not a green flag.",
        "psych_title": f"Why {t} feels like fate",
        "psych_body": "Intensity is not intimacy. That anxious activation you mistake for sparks is often dysregulation your nervous system recognizes as familiar.",
        "shift_title": "The boundary script",
        "shift_script": "\"I care about this connection, and I need consistency to feel safe. I'll step back until my needs are met.\"",
        "shift_label": "Say this:",
        "takeaway": "You don't have to abandon yourself to be chosen.",
        "quote": "You are allowed to want peace more than you want to be understood.",
        "author": "Relationship & Psychology",
        "topic": t,
    }


def dated_folder(topic):
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    folder = OUTPUT / f"{day}_{slugify(topic)}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def search_youtube(query, limit=5):
    """Football-style trend search: find top relationship videos for a topic."""
    args = ytdlp_base() + ["--default-search", "ytsearch", "--max-downloads", str(limit),
                           "--skip-download", "-J", f"ytsearch{limit}:{query}"]
    r = run(args, capture=True)
    data = json.loads(r.stdout)
    entries = data.get("entries", []) if data.get("_type") == "playlist" else [data]
    out = []
    for e in entries:
        if not e:
            continue
        out.append({
            "url": e.get("webpage_url") or f"https://www.youtube.com/watch?v={e.get('id')}",
            "title": e.get("title"),
            "channel": e.get("channel") or e.get("uploader"),
            "duration": e.get("duration"),
        })
    return out


def cut_reel_from_source(job_id, source, hook):
    """Football-style moments -> cut pipeline: moments.py then cut.py.
    Both write into the same package job dir so later steps share it."""
    jd = job_dir(job_id)
    # Step A: moments (finds best segments; writes to its own hashed job dir)
    subprocess.run(["python", "scripts/moments.py", source, "--top", "3", "--min", "15", "--max", "45"],
                   cwd=ROOT, check=True)
    # locate the dir moments.py created (common.job_dir hashes the source)
    moments_jd = job_dir(source)
    # copy moments artifacts into our package job dir
    for fname in ("candidates.json", "candidates.md", "transcript.json", "info.json"):
        s = moments_jd / fname
        if s.exists():
            shutil.copy2(s, jd / fname)
    # ensure source.mp4 is accessible to cut.py via candidates.json source path
    cands = load_json(jd / "candidates.json")
    if not cands.get("candidates"):
        raise RuntimeError("no moments found in source video")
    pick = cands["candidates"][0]
    # Step B: cut the best moment into a 9:16 reel (like football cut.py)
    subprocess.run(["python", "scripts/cut.py", str(jd), "--pick", str(pick["n"]),
                    "--layout", "blur", "--hook", hook],
                   cwd=ROOT, check=True)
    return jd / "edits" / f"clip_{pick['n']}.mp4"


def assemble(job_id, folder, data):
    d = Path(job_dir(job_id))
    # reel
    reel_src = d / "reel_9x16.mp4"
    if reel_src.exists():
        shutil.copy2(reel_src, folder / "reel_9x16.mp4")
    else:
        # football cut path writes to jobs/<id>/edits/clip_N.mp4
        for p in sorted((d / "edits").glob("*.mp4")) if (d / "edits").exists() else []:
            shutil.copy2(p, folder / "reel_9x16.mp4")
            break
    # carousel
    c_src = d / "carousel"
    c_dst = folder / "carousel"
    if c_src.exists():
        if c_dst.exists():
            shutil.rmtree(c_dst)
        shutil.copytree(c_src, c_dst)
    # quote card
    q_src = d / "quote_card" / "quote_card_4x5.png"
    if q_src.exists():
        shutil.copy2(q_src, folder / "quote_card_4x5.png")
    # captions
    cap_src = d / "captions" / "captions.md"
    if cap_src.exists():
        shutil.copy2(cap_src, folder / "captions.md")
    manifest = {"topic": data.get("topic"), "folder": str(folder),
                "created_at": datetime.now(timezone.utc).isoformat(), "data": data}
    (folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    return folder


def run_module(argv):
    sys.argv = argv
    # each module's main() reads sys.argv


def cmd_generate(args):
    topic = args.topic
    data = distill(topic)
    for k in ("headline", "sub", "pattern_title", "pattern_body", "psych_title", "psych_body",
              "shift_title", "shift_script", "shift_label", "takeaway", "quote", "author"):
        v = getattr(args, k, None)
        if v:
            data[k] = v
    hook = args.hook or data["headline"]
    hook = " ".join(hook.split()[:8])  # max 8 words

    import uuid
    job_id = str(uuid.uuid4())[:8]
    jd = job_dir(job_id)

    # Step 2: reel — football-style: find video -> moments -> cut
    reel_path = None
    if args.source:
        src = topic  # positional arg holds the url/file when --source flag is set
    else:
        # search YouTube for relationship videos on this topic (like trends.py)
        results = search_youtube(topic)
        if not results:
            sys.exit(f"No videos found for topic: {topic}")
        src = results[0]["url"]
        data["source_title"] = results[0]["title"]
        data["source_channel"] = results[0]["channel"]

    reel_path = cut_reel_from_source(job_id, src, hook)
    # place reel where carousel/quote/captions expect it
    shutil.copy2(reel_path, jd / "reel_9x16.mp4")

    # derive headline from video title if available
    if data.get("source_title"):
        data["headline"] = data["source_title"][:80]
        hook = " ".join(data["headline"].split()[:8])

    # Step 3: carousel
    run_module(["carousel", job_id, "--slug", slugify(topic),
                "--headline", data["headline"], "--sub", data["sub"],
                "--pattern-title", data["pattern_title"], "--pattern-body", data["pattern_body"],
                "--psych-title", data["psych_title"], "--psych-body", data["psych_body"],
                "--shift-title", data["shift_title"], "--shift-script", data["shift_script"],
                "--shift-label", data["shift_label"], "--takeaway", data["takeaway"]])
    carousel_main()

    # Step 4: quote card
    run_module(["quote_card", job_id, "--slug", slugify(topic), "--quote", data["quote"], "--author", data["author"]])
    quote_main()

    # Step 5: captions
    run_module(["captions", job_id, "--slug", slugify(topic),
                "--headline", data["headline"], "--takeaway", data["takeaway"],
                "--shift-script", data["shift_script"], "--topic", topic])
    captions_main()

    folder = assemble(job_id, dated_folder(topic), data)
    print(f"PACKAGE COMPLETE -> {folder}")
    print("Contents:")
    for p in sorted(folder.rglob("*")):
        if p.is_file():
            print(" ", p.relative_to(folder))

    # optional auto-schedule
    if args.schedule_platform and args.schedule_every:
        from scheduler import Scheduler
        sched = Scheduler()
        now = datetime.now(timezone.utc)
        reel = folder / "reel_9x16.mp4"
        caption = data["headline"] + "\n\n" + " ".join(["#datingadvice", "#relationshipgoals", "#attachmentstyle", "#greenflags", "#healingafterheartbreak"])
        if reel.exists():
            for i in range(args.schedule_count):
                run_at = now + timedelta(hours=args.schedule_every * i)
                sched.add(args.schedule_platform, str(reel), caption, run_at.isoformat(),
                          title=data["headline"], every_minutes=args.schedule_every * 60, times=args.schedule_count)
            print(f"Scheduled {args.schedule_count} reel posts every {args.schedule_every}h on {args.schedule_platform}")


def main():
    ap = argparse.ArgumentParser(description="Relationship & Psychology Content Factory")
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="generate a full content package (football-style video pipeline)")
    g.add_argument("topic", help="topic, or a youtube/video url to cut a reel from")
    g.add_argument("--source", action="store_true", help="treat topic arg as a video url/file to cut the reel from")
    g.add_argument("--hook", help="hook banner text (max 8 words)")
    for k in ("headline", "sub", "pattern_title", "pattern_body", "psych_title", "psych_body",
              "shift_title", "shift_script", "shift_label", "takeaway", "quote", "author"):
        g.add_argument(f"--{k}")
    g.add_argument("--schedule-platform", choices=["facebook", "youtube", "tiktok"])
    g.add_argument("--schedule-every", type=int, help="re-post every N hours")
    g.add_argument("--schedule-count", type=int, default=5, help="how many scheduled posts")
    g.set_defaults(func=cmd_generate)

    s = sub.add_parser("schedule", help="queue managed posts (see scripts/scheduler.py)")
    s.add_argument("action", choices=["add", "list", "remove", "run-once", "start"])
    s.add_argument("--platform"); s.add_argument("--file"); s.add_argument("--caption")
    s.add_argument("--title"); s.add_argument("--at"); s.add_argument("--id")
    s.add_argument("--every", type=int); s.add_argument("--times", type=int)
    s.set_defaults(func=lambda a: __import__("scheduler", fromlist=["main"]).main() or None)

    args = ap.parse_args()
    if args.cmd == "schedule":
        import scheduler
        sys.argv = ["scheduler", args.action] + ([
            "--platform", args.platform] if args.platform else []) + ([
            "--file", args.file] if args.file else []) + ([
            "--caption", args.caption] if args.caption else []) + ([
            "--title", args.title] if args.title else []) + ([
            "--at", args.at] if args.at else []) + ([
            "--id", args.id] if args.id else []) + ([
            "--every", str(args.every)] if args.every else []) + ([
            "--times", str(args.times)] if args.times else [])
        scheduler.main()
    else:
        args.func(args)


if __name__ == "__main__":
    main()
