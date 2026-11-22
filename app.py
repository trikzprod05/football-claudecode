from flask import Flask, request, jsonify, send_from_directory
import os, subprocess, requests, json
from pathlib import Path
from datetime import datetime, timezone

app = Flask(__name__, static_folder=".")
ROOT = os.path.dirname(os.path.abspath(__file__))
OUTPUT = Path(ROOT) / "output"
SCHEDULE = OUTPUT / "schedule.json"

@app.route("/")
def home():
    return send_from_directory(ROOT, "index.html")

@app.route("/check", methods=["POST"])
def check():
    data = request.json or {}
    fb = data.get("fb","").strip()
    if not fb:
        return jsonify({"ok": False, "msg": "Missing token"})
    r = requests.get("https://graph.facebook.com/v19.0/me", params={"access_token": fb}, timeout=15)
    return jsonify({"ok": r.ok, "msg": r.text[:200]})

@app.route("/post", methods=["POST"])
def post():
    data = request.json or {}
    token = data.get("fb","").strip()
    page_id = data.get("page_id","").strip()
    file = data.get("file","").strip()
    path = os.path.join(ROOT, file)
    if not (token and page_id and os.path.exists(path)):
        return jsonify({"ok": False, "msg": "Missing token/page/file"})
    with open(path, "rb") as f:
        r = requests.post(
            f"https://graph.facebook.com/v19.0/{page_id}/videos",
            data={"access_token": token, "description": data.get("desc","")},
            files={"source": f},
            timeout=300,
        )
    return jsonify({"ok": r.ok, "msg": r.text[:300]})

@app.route("/create", methods=["POST"])
def create():
    data = request.json or {}
    q = data.get("query","Football").strip() or "Football"
    try:
        subprocess.run(["python3","scripts/trends.py","--query",q,"--hours","0","--limit","50"], cwd=ROOT, check=True, timeout=300)
        # parse top trending video URL from trends.md
        import re
        trends_path = os.path.join(ROOT, "trends.md")
        url = None
        if os.path.exists(trends_path):
            with open(trends_path) as f:
                content = f.read()
            # find any youtube URL
            m = re.search(r'https?://www\.youtube\.com/watch\?v=[\w-]+', content)
            if m:
                url = m.group(0)
            else:
                # fallback: any https URL
                m = re.search(r'https?://[^\s)]+', content)
                if m:
                    url = m.group(0)
        if url:
            subprocess.run(["python3","scripts/moments.py",url,"--top","3"], cwd=ROOT, check=True, timeout=600)
            # find the job dir
            import glob as g
            job_dirs = sorted(g.glob(os.path.join(ROOT, "jobs", "*")), key=os.path.getmtime, reverse=True)
            if job_dirs:
subprocess.run(["python3","scripts/cut.py", job_dirs[0], "--pick", "1", "--layout", "blur", "--captions", "none"], cwd=ROOT, check=True, timeout=600)
            return jsonify({"ok": True, "msg": "Clip created from top trending video!"})
        debug = ""
        if os.path.exists(trends_path):
            with open(trends_path) as f:
                debug = f.read()[:300]
        return jsonify({"ok": False, "msg": "No URL. trends.md: " + debug})
    except Exception as e:
        return jsonify({"ok": False, "msg": str(e)})

@app.route("/api/videos")
def api_videos():
    exts = {".mp4",".webm",".mov",".mkv"}
    files = [f for f in os.listdir(ROOT) if os.path.splitext(f)[1].lower() in exts]
    return jsonify({"videos": sorted(files)})

@app.route("/record", methods=["POST"])
def record():
    data = request.json or {}
    url = data.get("url","").strip()
    dur = int(data.get("duration", 300))
    if not url:
        return jsonify({"ok": False, "msg": "Missing URL"})
    out = os.path.join(ROOT, "match.mp4")
    try:
        subprocess.run(["ffmpeg","-y","-i",url,"-t",str(dur),"-c","copy",out], cwd=ROOT, check=True, timeout=dur+60)
        subprocess.run(["python3","scripts/moments.py",out,"--top","3"], cwd=ROOT, check=True, timeout=600)
        import glob as g
        job_dirs = sorted(g.glob(os.path.join(ROOT, "jobs", "*")), key=os.path.getmtime, reverse=True)
        if job_dirs:
            subprocess.run(["python3","scripts/cut.py", job_dirs[0], "--pick", "1", "--layout", "blur", "--captions", "none"], cwd=ROOT, check=True, timeout=600)
        return jsonify({"ok": True, "msg": "Recorded and clipped!"})
    except Exception as e:
        return jsonify({"ok": False, "msg": str(e)})

def files(filename):
    return send_from_directory(ROOT, filename)


@app.route("/generate", methods=["POST"])
def generate():
    data = request.json or {}
    topic = data.get("topic", "").strip()
    if not topic:
        return jsonify({"ok": False, "msg": "Missing topic"})
    cmd = ["python", "scripts/content_factory.py", "generate", topic]
    if data.get("source"):
        cmd += ["--source"]
    if data.get("hook"):
        cmd += ["--hook", data["hook"]]
    for k in ("headline", "sub", "pattern_title", "pattern_body", "psych_title", "psych_body",
              "shift_title", "shift_script", "shift_label", "takeaway", "quote", "author"):
        if data.get(k):
            cmd += [f"--{k}", str(data[k])]
    if data.get("schedule_platform"):
        cmd += ["--schedule-platform", data["schedule_platform"],
                "--schedule-every", str(data.get("schedule_every", 1)),
                "--schedule-count", str(data.get("schedule_count", 5))]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    folder = None
    for line in r.stdout.splitlines():
        if line.startswith("PACKAGE COMPLETE ->"):
            folder = line.split("->", 1)[1].strip()
    return jsonify({"ok": r.returncode == 0, "msg": r.stdout[-1500:] or r.stderr[-500:],
                    "folder": folder, "stderr": r.stderr[-500:]})


@app.route("/schedule", methods=["POST"])
def schedule_add():
    data = request.json or {}
    platform = data.get("platform"); file = data.get("file")
    caption = data.get("caption"); at = data.get("at")
    if not (platform and file and caption and at):
        return jsonify({"ok": False, "msg": "Need platform, file, caption, at"})
    cmd = ["python", "scripts/scheduler.py", "add", "--platform", platform,
           "--file", file, "--caption", caption, "--at", at]
    if data.get("title"): cmd += ["--title", data["title"]]
    if data.get("every"): cmd += ["--every", str(data["every"])]
    if data.get("times"): cmd += ["--times", str(data["times"])]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return jsonify({"ok": r.returncode == 0, "msg": (r.stdout or r.stderr).strip()})


@app.route("/queue", methods=["GET"])
def queue():
    if not SCHEDULE.exists():
        return jsonify({"queue": []})
    try:
        items = json.loads(SCHEDULE.read_text(encoding="utf-8"))
    except Exception:
        items = []
    return jsonify({"queue": items})


@app.route("/run-once", methods=["POST"])
def run_once():
    r = subprocess.run(["python", "scripts/scheduler.py", "run-once"], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return jsonify({"ok": r.returncode == 0, "msg": (r.stdout or r.stderr).strip()})


@app.route("/relationship")
def relationship():
    return send_from_directory(ROOT, "relationship.html")


@app.route("/<path:filename>")
def files(filename):
    return send_from_directory(ROOT, filename)

@app.route("/screen-record", methods=["POST"])
def screen_record():
    data = request.json or {}
    dur = int(data.get("duration", 60))
    out = os.path.join(ROOT, "screen.mp4")
    try:
        subprocess.run(["ffmpeg","-y","-f","gdigrab","-framerate","30","-i","desktop","-t",str(dur),"-c:v","libx264","-preset","fast","-crf","23",out], cwd=ROOT, check=True, timeout=dur+30)
        subprocess.run(["python3","scripts/moments.py",out,"--top","3"], cwd=ROOT, check=True, timeout=600)
        import glob as g
        job_dirs = sorted(g.glob(os.path.join(ROOT, "jobs", "*")), key=os.path.getmtime, reverse=True)
        if job_dirs:
            subprocess.run(["python3","scripts/cut.py", job_dirs[0], "--pick", "1", "--layout", "blur", "--captions", "none"], cwd=ROOT, check=True, timeout=600)
        return jsonify({"ok": True, "msg": "Screen recorded and clipped!"})
    except Exception as e:
        return jsonify({"ok": False, "msg": str(e)})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))