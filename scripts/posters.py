"""Cross-platform posters.

Reads tokens from config.json (keys: facebook.page_id/token, youtube.token, tiktok.token).
Returns dicts: {"ok": bool, "msg": str, "post_id": str|None, "url": str|None}.
No posting happens without a configured token.
"""
import json, sys, requests
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config.json"


def load_config():
    if not CONFIG.exists():
        return {}
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def _cfg(section, key):
    c = load_config()
    return (c.get(section) or {}).get(key, "")


def post_facebook(file, caption, page_id=None, token=None):
    page_id = page_id or _cfg("facebook", "page_id")
    token = token or _cfg("facebook", "token")
    if not (token and page_id):
        return {"ok": False, "msg": "Facebook not configured (set facebook.page_id + facebook.token in config.json)"}
    p = Path(file)
    if not p.exists():
        return {"ok": False, "msg": f"file not found: {file}"}
    is_vid = p.suffix.lower() in (".mp4", ".mov", ".mkv", ".webm")
    if is_vid:
        url = f"https://graph.facebook.com/v19.0/{page_id}/videos"
        with open(p, "rb") as f:
            r = requests.post(url, data={"access_token": token, "description": caption},
                              files={"source": f}, timeout=600)
    else:
        url = f"https://graph.facebook.com/v19.0/{page_id}/photos"
        with open(p, "rb") as f:
            r = requests.post(url, data={"access_token": token, "caption": caption},
                              files={"source": f}, timeout=300)
    try:
        js = r.json()
    except Exception:
        js = {}
    return {"ok": r.ok, "msg": r.text[:400], "post_id": js.get("id"), "url": js.get("post_id") or js.get("id")}


def post_youtube(file, title, description, token=None):
    token = token or _cfg("youtube", "token")
    if not token:
        return {"ok": False, "msg": "YouTube not configured (set youtube.token in config.json)"}
    p = Path(file)
    if not p.exists():
        return {"ok": False, "msg": f"file not found: {file}"}
    # initiate resumable upload
    init = requests.post(
        "https://www.googleapis.com/upload/youtube/v3/videos?part=snippet,status",
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Type": "video/mp4",
                 "X-Upload-Content-Length": str(p.stat().st_size)},
        json={"snippet": {"title": title, "description": description},
              "status": {"privacyStatus": "private"}}, timeout=60)
    if not init.ok:
        return {"ok": False, "msg": init.text[:400]}
    location = init.headers.get("Location")
    if not location:
        return {"ok": False, "msg": "no upload url from youtube"}
    with open(p, "rb") as f:
        r = requests.put(location, data=f, headers={"Content-Length": str(p.stat().st_size),
                                                    "Content-Type": "video/mp4"}, timeout=600)
    try:
        js = r.json()
    except Exception:
        js = {}
    return {"ok": r.ok, "msg": r.text[:400], "post_id": js.get("id"),
            "url": f"https://youtu.be/{js.get('id')}" if js.get("id") else None}


def post_tiktok(file, caption, token=None):
    token = token or _cfg("tiktok", "token")
    if not token:
        return {"ok": False, "msg": "TikTok not configured (set tiktok.token in config.json)"}
    p = Path(file)
    if not p.exists():
        return {"ok": False, "msg": f"file not found: {file}"}
    # init upload
    r = requests.post("https://open.tiktokapis.com/v2/post/publish/video/init/",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json={"post_info": {"title": caption[:150], "privacy_level": "SELF_TO_ONLY",
                            "disable_duet": False, "disable_comment": False,
                            "disable_stitch": False, "video_cover_timestamp_ms": 1000},
              "source_info": {"source": "FILE_UPLOAD", "video_size": p.stat().st_size,
                              "chunk_size": p.stat().st_size, "total_chunk_count": 1}}, timeout=60)
    if not r.ok:
        return {"ok": False, "msg": r.text[:400]}
    js = r.json()
    data = js.get("data", {})
    upload_url = data.get("upload_url")
    publish_id = data.get("publish_id")
    if not upload_url:
        return {"ok": False, "msg": r.text[:400]}
    with open(p, "rb") as f:
        r = requests.put(upload_url, data=f, headers={"Content-Type": "video/mp4"}, timeout=600)
    if not r.ok:
        return {"ok": False, "msg": r.text[:400]}
    # status poll
    st = requests.post("https://open.tiktokapis.com/v2/post/publish/status/fetch/",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json={"publish_id": publish_id}, timeout=60)
    try:
        sj = st.json()
    except Exception:
        sj = {}
    return {"ok": st.ok, "msg": st.text[:400], "post_id": publish_id}


def post(platform, file, caption, title=None, page_id=None, token=None):
    if platform == "facebook":
        return post_facebook(file, caption, page_id=page_id, token=token)
    if platform == "youtube":
        return post_youtube(file, title or caption[:100], caption, token=token)
    if platform == "tiktok":
        return post_tiktok(file, caption, token=token)
    return {"ok": False, "msg": f"unknown platform: {platform}"}


if __name__ == "__main__":
    print(posters := {"note": "import this module; config.json required for real posting"})
