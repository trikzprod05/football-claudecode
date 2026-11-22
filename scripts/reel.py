"""Produce a 9:16 (1080x1920) Reel/Short with hook banner + burned subtitles.

Modes:
  --source <url|file>   cut a reel from a video (whisper transcription + captions)
  --topic <text>        generate from scratch: TTS voiceover + title card

Output: jobs/<id>/reel_9x16.mp4  (H.264, yuv420p, 30fps, AAC)
"""
import argparse, sys, subprocess
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import job_dir, run, save_json, tool, ytdlp_base, is_url, ffprobe

W, H = 1080, 1920
CAP_Y = 1560  # subtitles above the bottom UI zone


def ts(t):
    t = max(0, t); h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def esc(s):
    return s.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def wrap(text, width):
    lines, cur = [], ""
    for wd in text.split():
        t = (cur + " " + wd).strip()
        if len(t) > width and cur:
            lines.append(cur); cur = wd
        else:
            cur = t
    if cur:
        lines.append(cur)
    return lines


def build_ass(words, s0, e0, hook, cap_y):
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Arial Black,84,&H00FFFFFF,&H00000000,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,10,0,5,60,60,0,1
Style: Hook,Arial Black,70,&H00FFFFFF,&H00000000,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,10,0,8,70,70,220,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    ws = [dict(w) for w in words if s0 <= w["s"] < e0 and w.get("w")]
    groups, cur = [], []
    for w in ws:
        if cur and (len(cur) == 4 or w["s"] - cur[-1]["e"] > 0.7 or cur[-1]["w"][-1:] in ".?!"):
            groups.append(cur); cur = []
        cur.append(w)
    if cur:
        groups.append(cur)
    hook_end = 3.0 if hook else 0
    for gi, g in enumerate(groups):
        g_end = groups[gi + 1][0]["s"] if gi + 1 < len(groups) else g[-1]["e"] + 0.5
        g_end = min(g_end, g[-1]["e"] + 0.8)
        for k, w in enumerate(g):
            a = w["s"] - s0; b = (g[k + 1]["s"] - s0) if k + 1 < len(g) else g_end - s0
            if b <= a:
                continue
            parts = []
            for j, x in enumerate(g):
                t = esc(x["w"].upper())
                parts.append("{\\c&H00E5E500&}" + t + "{\\c&HFFFFFF&}" if j == k else t)
            pop = "{\\fscx115\\fscy115\\t(0,80,\\fscx100\\fscy100)}" if k == 0 else ""
            ev.append(f"Dialogue: 0,{ts(a)},{ts(b - 0.05)},Cap,,0,0,0,,{{\\pos({W // 2},{cap_y})}}{pop}{' '.join(parts)}")
    if hook:
        ev.append(f"Dialogue: 1,{ts(0)},{ts(hook_end)},Hook,,0,0,0,,{{\\fad(200,300)\\fscx90\\fscy90\\t(0,150,\\fscx100\\fscy100)\\an8}}{esc(hook)}")
    return hdr + "\n".join(ev) + "\n"


def download(url, d):
    vid = d / "source.mp4"
    if vid.exists():
        return vid
    info = {}
    import json
    r = run(ytdlp_base() + ["-J", url], capture=True)
    info = json.loads(r.stdout)
    args = ytdlp_base() + ["-f", "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080]/b",
                           "--merge-output-format", "mp4", "-o", str(vid)]
    dur = info.get("duration") or 0
    if dur > 900:
        args += ["--download-sections", f"*0-900"]
    run(args + [url])
    save_json(d / "info.json", {k: info.get(k) for k in ("id", "title", "uploader", "channel", "webpage_url", "duration")})
    return vid


def transcribe(wav, d):
    out = d / "transcript.json"
    if out.exists():
        import json
        return json.loads(out.read_text(encoding="utf-8"))
    from faster_whisper import WhisperModel
    import wave, numpy as np
    try:
        import ctranslate2
        cuda = ctranslate2.get_cuda_device_count() > 0
    except Exception:
        cuda = False
    with wave.open(str(wav)) as w:
        pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768

    def run_on(device):
        model = WhisperModel("small", device=device, compute_type="float16" if device == "cuda" else "int8")
        segs, _ = model.transcribe(pcm, word_timestamps=True, vad_filter=True)
        return [{"w": w.word.strip(), "s": round(w.start, 2), "e": round(w.end, 2)}
                for s in segs for w in (s.words or [])]
    try:
        words = run_on("cuda" if cuda else "cpu")
    except RuntimeError as e:
        print(f"GPU unavailable ({str(e)[:80]}), using CPU")
        words = run_on("cpu")
    import json
    out.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
    return words


def select_segment(words, dur):
    """Pick a 20-45s hook segment starting near the beginning, skipping filler."""
    if not words:
        return 0.0, min(45.0, dur)
    start = words[0]["s"]
    end = min(45.0, dur)
    if end - start < 20:
        end = min(dur, start + 20)
    return round(start, 2), round(end, 2)


def cut_reel(src, s0, e0, hook, out_mp4, d):
    wav = d / "audio.wav"
    run([tool("ffmpeg"), "-y", "-v", "error", "-i", str(src), "-ac", "1", "-ar", "16000", str(wav)])
    words = transcribe(wav, d)
    s0, e0 = select_segment(words, float(ffprobe(src)["format"]["duration"]))
    ass = d / "reel.ass"
    ass.write_text(build_ass(words, s0, e0, hook, CAP_Y), encoding="utf-8")
    # blur-fill layout: centre the speaker, blurred sides
    v = (f"[0:v]split[a][b];[a]scale=-2:{H},crop={W}:{H},boxblur=24:2,eq=brightness=-0.10[bg];"
         f"[b]scale={W}:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2[v]")
    sub = str(ass).replace("\\", "/").replace(":", "\\:")
    v = v + f";[v]fps=30,subtitles='{sub}'[vo]"
    run([tool("ffmpeg"), "-y", "-v", "error", "-ss", f"{s0:.2f}", "-to", f"{e0:.2f}", "-i", str(src),
         "-filter_complex", v, "-map", "[vo]", "-map", "0:a?",
         "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
         "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart",
         str(out_mp4)])
    return s0, e0


def topic_video(topic, hook, out_mp4, d):
    """From scratch: TTS voiceover over a warm title card with the hook banner."""
    import edge_tts, asyncio, json
    from PIL import Image, ImageDraw
    mp3 = d / "voice.mp3"
    async def _tts():
        comm = edge_tts.Communicate(topic, voice="en-US-AriaNeural")
        await comm.save(str(mp3))
    asyncio.run(_tts())
    dur = float(ffprobe(mp3)["format"]["duration"])
    # title card image
    img = Image.new("RGB", (W, H), "#FAF7F0")
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, 30, H], fill="#C9614A")
    from PIL import ImageFont
    try:
        f = ImageFont.truetype(r"C:\Windows\Fonts\timesbd.ttf", 74)
    except Exception:
        f = ImageFont.load_default()
    lines = wrap(hook, 32)
    th = sum(draw.textbbox((0, 0), ln, font=f)[3] - draw.textbbox((0, 0), ln, font=f)[1] for ln in lines) + (len(lines) - 1) * 20
    y = (H - th) // 2
    for ln in lines:
        tb = draw.textbbox((0, 0), ln, font=f)
        tw = tb[2] - tb[0]; hh = tb[3] - tb[1]
        draw.text(((W - tw) // 2, y), ln, font=f, fill="#242424")
        y += hh + 20
    png = d / "title.png"
    img.save(str(png))
    run([tool("ffmpeg"), "-y", "-v", "error", "-loop", "1", "-i", str(png), "-i", str(mp3),
         "-filter_complex", f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=30[vo]",
         "-map", "[vo]", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
         "-t", f"{dur:.2f}", "-movflags", "+faststart", str(out_mp4)])
    return dur


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job"); ap.add_argument("--slug", required=True)
    ap.add_argument("--source", help="video url or file")
    ap.add_argument("--topic", help="generate from scratch with TTS")
    ap.add_argument("--hook", required=True, help="hook banner text (max 8 words)")
    a = ap.parse_args()
    d = job_dir(a.job)
    out = d / "reel_9x16.mp4"
    if a.source:
        src = download(a.source, d) if is_url(a.source) else Path(a.source)
        s0, e0 = cut_reel(src, 0, 0, a.hook, out, d)
        meta = {"source": str(src), "start": s0, "end": e0, "hook": a.hook, "size": [W, H]}
    else:
        dur = topic_video(a.topic, a.hook, out, d)
        meta = {"topic": a.topic, "duration": dur, "hook": a.hook, "size": [W, H]}
    save_json(d / "reel_meta.json", meta)
    print(f"reel -> {out}")


if __name__ == "__main__":
    main()
