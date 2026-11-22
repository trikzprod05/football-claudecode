"""Scheduling engine for timed cross-platform posting.

Queue lives in output/schedule.json. A background thread checks every 30 s and
posts anything whose run_at has passed. Supports one-off posts and recurring
``--every`` posts (e.g. every 1 hour) that re-queue themselves after posting.
"""
import json, os, sys, threading, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from posters import post
from common import ROOT  # noqa: E402

DEFAULT_OUTPUT = ROOT / "output"
POLL = 30


def _now():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


class Scheduler:
    def __init__(self, output=DEFAULT_OUTPUT):
        self.output = Path(output)
        self.output.mkdir(parents=True, exist_ok=True)
        self.queue_path = self.output / "schedule.json"
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None

    def _load(self):
        if not self.queue_path.exists():
            return []
        try:
            return json.loads(self.queue_path.read_text(encoding="utf-8"))
        except Exception:
            return []

    def _save(self, items):
        self.queue_path.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")

    def add(self, platform, file, caption, run_at, title=None, every_minutes=None, times=None):
        items = self._load()
        item = {
            "id": f"{int(_now().timestamp() * 1000)}",
            "platform": platform,
            "file": str(file),
            "caption": caption,
            "title": title or caption[:90],
            "run_at": _iso(_parse(run_at)),
            "status": "pending",
            "every_minutes": every_minutes,
            "times": times,
            "posted_at": None,
            "post_id": None,
            "msg": None,
        }
        items.append(item)
        self._save(items)
        return item["id"]

    def list(self):
        return self._load()

    def remove(self, id_):
        items = [i for i in self._load() if i["id"] != id_]
        self._save(items)

    def _post_one(self, item):
        try:
            res = post(item["platform"], item["file"], item["caption"], title=item["title"])
        except Exception as e:
            res = {"ok": False, "msg": str(e)}
        item["posted_at"] = _iso(_now())
        item["msg"] = res.get("msg", "")
        item["post_id"] = res.get("post_id")
        item["status"] = "posted" if res.get("ok") else "failed"
        return res.get("ok", False)

    def run_pending(self):
        items = self._load()
        changed = False
        now = _now()
        for item in items:
            if item["status"] != "pending":
                continue
            if _parse(item["run_at"]) > now:
                continue
            ok = self._post_one(item)
            changed = True
            every = item.get("every_minutes")
            times = item.get("times")
            if ok and every:
                remaining = None
                if times is not None:
                    remaining = times - 1
                    if remaining <= 0:
                        item["status"] = "completed"
                        continue
                    item["times"] = remaining
                item["run_at"] = _iso(now + timedelta(minutes=every))
                item["status"] = "pending"
                item["posted_at"] = None
                item["msg"] = None
                item["post_id"] = None
        if changed:
            self._save(items)
        return changed

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()

        def loop():
            while not self._stop.is_set():
                try:
                    self.run_pending()
                except Exception:
                    pass
                self._stop.wait(POLL)

        self._thread = threading.Thread(target=loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["add", "list", "remove", "run-once", "start"])
    ap.add_argument("--platform"); ap.add_argument("--file"); ap.add_argument("--caption")
    ap.add_argument("--title"); ap.add_argument("--at"); ap.add_argument("--id")
    ap.add_argument("--every", type=int, help="re-queue every N minutes")
    ap.add_argument("--times", type=int, help="total times to post (with --every)")
    a = ap.parse_args()
    sched = Scheduler()
    if a.command == "add":
        if not (a.platform and a.file and a.caption and a.at):
            sys.exit("add needs --platform --file --caption --at")
        iid = sched.add(a.platform, a.file, a.caption, a.at, title=a.title,
                        every_minutes=a.every, times=a.times)
        print(f"scheduled {iid}: {a.platform} at {a.at}")
    elif a.command == "list":
        for i in sched.list():
            print(f"{i['id']}  {i['status']:10} {i['platform']:10} {i['run_at']}  {i['file']}  {i.get('msg','')}")
    elif a.command == "remove":
        if not a.id:
            sys.exit("remove needs --id")
        sched.remove(a.id); print(f"removed {a.id}")
    elif a.command == "run-once":
        sched.run_pending(); print("ran pending")
    elif a.command == "start":
        sched.start()
        print("scheduler running (Ctrl-C to stop)")
        try:
            while True:
                time.sleep(60)
        except KeyboardInterrupt:
            sched.stop()


if __name__ == "__main__":
    main()
