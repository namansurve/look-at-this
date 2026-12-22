#!/usr/bin/env python3
"""lat.py - the engine behind the "look at this" research skill.

The AI orchestrates; this file does the fetching. Runs anywhere Python 3.9+ runs.

Every command prints JSON (or short text) and keeps raw files in
<home>/data/<video_id>/ so nothing is fetched twice.

Settings come from environment variables first, then config.env (next to
SKILL.md, or in the home folder):
  GEMINI_API_KEY   optional, your own free key (frames, `watch`, audio fallback)
  LAT_HOME         where data and notes go (default: ~/look-at-this)
  LAT_VAULT        where notes go (default: <home>/Research, works as an Obsidian vault)
  LAT_TZ           time zone for note dates, e.g. Asia/Kolkata (default: this computer's)

  python3 lat.py doctor        check the setup, start here
  python3 lat.py suggest "figma auto layout"
  python3 lat.py search "q1" "q2" --n 8
  python3 lat.py meta ID [ID ...]
  python3 lat.py captions ID [--lang hi]
  python3 lat.py gaps ID
  python3 lat.py audio ID --ranges 120-180,300-340 [--engine whisper|gemini]
  python3 lat.py triggers ID
  python3 lat.py frames ID --at 75,130.5
  python3 lat.py look ID --at 75,130.5 [--fix "what was wrong"]
  python3 lat.py watch ID --ranges 0-600,600-1200 [--visual]   (backup: Gemini watches the link)
  python3 lat.py comments ID [--n 40]
  python3 lat.py find ID "phrase"
  python3 lat.py save-video ID --insights insights.md [--run "Run title"]
  python3 lat.py save-run --title T --ask "..." --ids a,b --summary summary.md
  python3 lat.py import-pending <folder>
"""
import argparse, base64, json, os, random, re, shutil, subprocess, sys, time
import urllib.error, urllib.parse, urllib.request
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE) if os.path.basename(HERE) == "scripts" else HERE


def read_config(path):
    """Tiny KEY=value reader. Environment variables always win over the file."""
    if not os.path.isfile(path):
        return
    for line in open(path, encoding="utf-8-sig"):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = (x.strip() for x in line.split("=", 1))
        v = v.strip("\"'")
        if v and not v.upper().startswith("PASTE"):
            os.environ.setdefault(k, v)


read_config(os.path.join(SKILL_DIR, "config.env"))
ROOT = os.path.abspath(os.path.expanduser(os.environ.get("LAT_HOME") or "~/look-at-this"))
read_config(os.path.join(ROOT, "config.env"))


def today():
    tz = os.environ.get("LAT_TZ")
    if tz:
        try:
            from zoneinfo import ZoneInfo
            return datetime.now(ZoneInfo(tz)).date().isoformat()
        except Exception:
            print(f"LAT_TZ '{tz}' not recognised, using this computer's date", file=sys.stderr)
    return datetime.now().date().isoformat()


ENGINE = os.path.join(ROOT, ".engine")
if os.path.isdir(os.path.join(ENGINE, "py")):
    sys.path.insert(0, os.path.join(ENGINE, "py"))
    os.environ["PATH"] = os.path.join(ENGINE, "py", "bin") + os.pathsep + os.environ.get("PATH", "")
DATA = os.path.join(ROOT, "data")
VAULT = os.path.expanduser(os.environ.get("LAT_VAULT") or os.path.join(ROOT, "Research"))
WHISPER_DIR = os.path.join(ENGINE, "models", "faster-whisper-small")

TEXT_MODELS = ["gemini-3.5-flash", "gemini-3.8-flash", "gemini-flash-latest", "gemini-3.5-flash-lite"]
POINTING = ["look at this", "look here", "as you can see", "you can see", "you'll see", "you will see", "see here",
            "notice", "over here", "right here", "this screen", "this button", "this icon", "this panel", "click on",
            "click here", "on the screen", "on screen", "let me show", "i'll show", "watch this", "here we have",
            "dekho", "yeh dekho", "ye dekho", "idhar", "yahan", "yaha", "dikhata", "dikha", "dikhega", "screen pe",
            "देखो", "देखिए", "यहां", "इधर", "दिखेगा"]
DEMO_CHAPTER = re.compile(r"demo|walkthrough|walk through|tutorial|build|showcase|live|screen|example|how to|"
                          r"scenario|project|case study", re.I)


def out(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=1))


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def is_blocked(msg):
    return "not a bot" in msg.lower() or "sign in to confirm" in msg.lower()


def retry(fn, tries=4, label="call"):
    """Exponential backoff with jitter. YouTube and Gemini both fail randomly."""
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            msg = str(e)
            if i == tries - 1 or is_blocked(msg):  # retrying a block only makes it last longer
                raise
            wait = (2 ** i) * 3 + random.uniform(0, 2)
            if "429" in msg:
                wait += 15
            log(f"{label}: {msg[:160]} - retry in {wait:.0f}s")
            time.sleep(wait)


def video_id(v):
    """Accept a bare id or any YouTube link."""
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([\w-]{11})", v) or re.fullmatch(r"([\w-]{11})", v)
    if not m:
        raise argparse.ArgumentTypeError(f"not a YouTube id or link: {v}")
    return m.group(1)


def vdir(vid):
    d = os.path.join(DATA, vid)
    os.makedirs(d, exist_ok=True)
    return d


def ts(sec):
    sec = int(sec)
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def link(vid, sec):
    return f"https://youtu.be/{vid}?t={int(sec)}"


# ---------------------------------------------------------------- yt-dlp
class Quiet:
    """Errors are reported once, as JSON, instead of long yt-dlp logs."""
    def debug(self, m): pass
    def info(self, m): pass
    def warning(self, m): pass
    def error(self, m): pass


def ydl(extra=None):
    import yt_dlp
    o = {"quiet": True, "logger": Quiet(), "no_warnings": True, "skip_download": True, "noprogress": True,
         "retries": 3, "extractor_retries": 3, "sleep_interval_requests": 0.5}
    o.update(extra or {})
    return yt_dlp.YoutubeDL(o)


def info(vid, refresh=False):
    """Full video info, cached. One heavy call per video."""
    p = os.path.join(vdir(vid), "info.json")
    if os.path.exists(p) and not refresh:
        return json.load(open(p, encoding="utf-8"))
    try:
        with ydl() as y:
            i = retry(lambda: y.sanitize_info(y.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False)),
                      tries=3, label=f"info {vid}")
    except Exception as e:
        if not is_blocked(str(e)):
            raise
        # YouTube blocked this machine: basic facts from oEmbed, captions must come from `watch`
        o = json.loads(urllib.request.urlopen(
            f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={vid}&format=json", timeout=20).read())
        return {"id": vid, "title": o.get("title", vid), "channel": o.get("author_name"), "blocked": True,
                "subtitles": {}, "automatic_captions": {}, "chapters": None, "duration": None}
    keep = {k: i.get(k) for k in ["id", "title", "channel", "channel_follower_count", "upload_date", "duration",
                                   "view_count", "like_count", "comment_count", "description", "chapters",
                                   "language", "tags", "categories", "subtitles", "automatic_captions",
                                   "webpage_url", "is_live", "was_live"]}
    json.dump(keep, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    return keep


def caption_tracks(i):
    """Real tracks only: manual captions and the original-language auto track. Never auto-translations."""
    manual = sorted((i.get("subtitles") or {}).keys())
    manual = [l for l in manual if l != "live_chat"]
    auto = i.get("automatic_captions") or {}
    orig = [l for l in auto if l.endswith("-orig")]
    lang = i.get("language")
    if not orig and lang and lang in auto:
        orig = [lang]
    return manual, orig


def cmd_meta(a):
    res = []
    for vid in a.ids:
        try:
            i = info(vid)
        except Exception as e:
            res.append({"id": vid, "error": str(e)[:200]}); continue
        manual, orig = caption_tracks(i)
        v, l = i.get("view_count") or 0, i.get("like_count")
        res.append({"id": vid, "title": i["title"], "channel": i.get("channel"),
                    "subscribers": i.get("channel_follower_count"), "date": i.get("upload_date"),
                    "length": ts(i.get("duration") or 0), "views": v, "likes": l,
                    "likes_per_1k": round(l * 1000 / v, 1) if l and v else None,
                    "language": i.get("language"), "manual_captions": manual, "auto_captions": orig,
                    "chapters": [f"{ts(c['start_time'])} {c['title']}" for c in (i.get("chapters") or [])],
                    "description": (i.get("description") or "")[:400], "url": link(vid, 0)})
        time.sleep(0.8)
    out(res)


def cmd_suggest(a):
    q = urllib.parse.quote(a.query)
    url = f"https://suggestqueries.google.com/complete/search?client=firefox&ds=yt&hl={a.hl}&q={q}"
    try:
        d = json.loads(urllib.request.urlopen(url, timeout=15).read().decode("utf-8", "ignore"))
        out(d[1])
    except Exception as e:
        out({"error": str(e)[:200]})


def cmd_search(a):
    seen, res = set(), []
    with ydl({"extract_flat": "in_playlist"}) as y:
        for q in a.queries:
            try:
                r = retry(lambda: y.extract_info(f"ytsearch{a.n}:{q}", download=False), label=f"search {q}")
            except Exception as e:
                res.append({"query": q, "error": str(e)[:200]}); continue
            for e in r.get("entries") or []:
                if not e or e.get("id") in seen or (e.get("duration") or 0) < 45:
                    continue  # skip Shorts and duplicates
                seen.add(e["id"])
                res.append({"id": e["id"], "title": e.get("title"), "channel": e.get("channel"),
                            "views": e.get("view_count"), "length": ts(e.get("duration") or 0), "query": q})
            time.sleep(1)
    out(res)


# ---------------------------------------------------------------- captions
def parse_json3(raw):
    segs, last = [], ""
    for ev in json.loads(raw).get("events", []):
        if "segs" not in ev:
            continue
        text = "".join(s.get("utf8", "") for s in ev["segs"]).replace("\n", " ").strip()
        text = re.sub(r"\s+", " ", text)
        if not text or text == last:
            continue  # auto captions repeat lines as they scroll
        start = ev.get("tStartMs", 0) / 1000
        segs.append({"start": round(start, 2), "end": round(start + ev.get("dDurationMs", 0) / 1000, 2), "text": text})
        last = text
    return segs


def get_captions(vid, lang=None):
    """Returns (segments, track_label) using a fallback chain; cached."""
    d = vdir(vid)
    cache = os.path.join(d, "captions.json")
    if os.path.exists(cache) and not lang:
        c = json.load(open(cache, encoding="utf-8")); return c["segments"], c["track"]
    i = info(vid)
    wc = os.path.join(d, "watch_captions.json")
    if i.get("blocked"):
        if os.path.exists(wc):
            c = json.load(open(wc, encoding="utf-8")); return c["segments"], c["track"]
        return [], None
    manual, orig = caption_tracks(i)
    order = []
    if lang:
        order += [("manual", l) for l in manual if l.split("-")[0] == lang]
        order += [("auto", l) for l in orig if l.split("-")[0] == lang]
    pref = (i.get("language") or "en").split("-")[0]
    order += [("manual", l) for l in manual if l.split("-")[0] == pref]
    order += [("manual", l) for l in manual if l.startswith(("en", "hi"))]
    order += [("auto", l) for l in orig]
    order += [("manual", l) for l in manual]
    tried = set()
    for kind, l in order:
        if (kind, l) in tried:
            continue
        tried.add((kind, l))
        tracks = (i["subtitles"] if kind == "manual" else i["automatic_captions"]).get(l) or []
        j = next((t for t in tracks if t.get("ext") == "json3"), None)
        if not j:
            continue
        try:
            with ydl() as y:
                raw = retry(lambda: y.urlopen(j["url"]).read().decode("utf-8"), label=f"captions {vid} {l}")
            segs = parse_json3(raw)
            if segs:
                track = f"{kind}:{l}"
                json.dump({"track": track, "segments": segs}, open(cache, "w", encoding="utf-8"), ensure_ascii=False)
                return segs, track
        except Exception as e:
            log(f"captions {vid} {l} failed: {str(e)[:150]}")
            if "429" in str(e):
                time.sleep(20)
    return [], None


def transcript_text(segs, vid):
    return "\n".join(f"[{ts(s['start'])}] {s['text']}" for s in segs)


def cmd_captions(a):
    segs, track = get_captions(a.id, a.lang)
    if not segs:
        note = "YouTube blocked this machine - use `watch`" if info(a.id).get("blocked") else \
            "no captions - use audio layer for the whole video"
        out({"id": a.id, "track": None, "note": note}); return
    p = os.path.join(vdir(a.id), "transcript.txt")
    open(p, "w", encoding="utf-8").write(transcript_text(segs, a.id))
    words = sum(len(s["text"].split()) for s in segs)
    print(json.dumps({"id": a.id, "track": track, "segments": len(segs), "words": words, "file": p}, ensure_ascii=False))
    if not a.quiet:
        print(open(p, encoding="utf-8").read())


def find_gaps(vid, segs, min_gap=20):
    dur = info(vid).get("duration") or 0
    gaps, prev = [], 0.0
    noise = re.compile(r"^\[?(music|applause|laughter|silence|संगीत|♪+)\]?$", re.I)
    for s in segs:
        if noise.match(s["text"].strip()):
            continue
        if s["start"] - prev >= min_gap:
            gaps.append([round(prev), round(s["start"])])
        prev = max(prev, s["end"])
    if dur and dur - prev >= min_gap:
        gaps.append([round(prev), round(dur)])
    return gaps


def cmd_gaps(a):
    segs, track = get_captions(a.id)
    if not segs:
        dur = info(a.id).get("duration") or 0
        out({"id": a.id, "track": None, "gaps": [[0, dur]], "note": "no captions at all"}); return
    gaps = find_gaps(a.id, segs, a.min)
    # very thin auto captions (few words per minute) are also a gap signal
    dur = info(a.id).get("duration") or 1
    wpm = sum(len(s["text"].split()) for s in segs) / (dur / 60)
    out({"id": a.id, "track": track, "words_per_min": round(wpm), "thin": wpm < 60,
         "gaps": gaps, "gap_seconds": sum(e - s for s, e in gaps)})


# ---------------------------------------------------------------- audio (layer 2)
def parse_ranges(r):
    out_ = []
    for part in r.split(","):
        s, e = part.split("-")
        out_.append((float(s), float(e)))
    return out_


def download_section(vid, start, end, kind):
    from yt_dlp.utils import download_range_func
    d = vdir(vid)
    name = f"{kind}_{int(start)}_{int(end)}"
    existing = [f for f in os.listdir(d) if f.startswith(name + ".")]
    if existing:
        return os.path.join(d, existing[0])
    fmt = "bestaudio[abr<=96]/bestaudio/best" if kind == "audio" else \
        "bv*[height<=720][ext=mp4]/bv*[height<=720]/best[height<=720]"
    opts = {"skip_download": False, "format": fmt, "outtmpl": os.path.join(d, name + ".%(ext)s"),
            "download_ranges": download_range_func(None, [(start, end)]), "force_keyframes_at_cuts": False}
    with ydl(opts) as y:
        retry(lambda: y.download([f"https://www.youtube.com/watch?v={vid}"]), label=f"download {name}")
    f = next(f for f in os.listdir(d) if f.startswith(name + ".") and not f.endswith(".part"))
    return os.path.join(d, f)


def to_wav(src):
    dst = src.rsplit(".", 1)[0] + ".wav"
    if not os.path.exists(dst):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-ac", "1", "-ar", "16000", dst], check=True)
    return dst


def has_whisper():
    import importlib.util
    return importlib.util.find_spec("faster_whisper") is not None


def whisper_segments(wav, offset, lang=None):
    from faster_whisper import WhisperModel
    model = WHISPER_DIR if os.path.exists(os.path.join(WHISPER_DIR, "model.bin")) else "small"
    m = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 4)
    segs, inf = m.transcribe(wav, language=lang, vad_filter=True, beam_size=1)
    res = [{"start": round(offset + s.start, 2), "end": round(offset + s.end, 2), "text": s.text.strip()} for s in segs]
    return res, inf.language


def gemini(parts, schema=None, temperature=0.2):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY not set. Get a free key at https://aistudio.google.com/apikey and put "
                           "it in config.env (see config.example.env). Captions and search work without it.")
    cfg = {"temperature": temperature}
    if schema:
        cfg.update({"responseMimeType": "application/json", "responseSchema": schema})
    body = json.dumps({"contents": [{"parts": parts}], "generationConfig": cfg}).encode()
    last = ""
    for m in TEXT_MODELS:
        for attempt in range(3):
            req = urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent", data=body,
                headers={"x-goog-api-key": key, "Content-Type": "application/json"})
            try:
                r = json.load(urllib.request.urlopen(req, timeout=240))
                c = r["candidates"][0]
                text = "".join(p.get("text", "") for p in c["content"]["parts"] if not p.get("thought"))
                if text.strip():
                    return text, m
                last = f"{m}: empty ({c.get('finishReason')})"
            except urllib.error.HTTPError as e:
                last = f"{m}: {e.code} {e.read().decode()[:200]}"
                if e.code in (429, 500, 503) and attempt < 2:
                    time.sleep(12 * (attempt + 1) + random.uniform(0, 3)); continue
            except Exception as e:
                last = f"{m}: {e}"
            break
        log(f"gemini: {last[:160]} - next model")
    raise RuntimeError(f"Gemini failed on every model. Last: {last[:300]}")


SEG_SCHEMA = {"type": "array", "items": {"type": "object", "properties": {
    "start_sec": {"type": "number"}, "text": {"type": "string"},
    "confidence": {"type": "string", "enum": ["high", "medium", "low"]}}, "required": ["start_sec", "text", "confidence"]}}


def gemini_audio(wav, offset):
    mp3 = wav.rsplit(".", 1)[0] + "_g.mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-b:a", "48k", mp3], check=True)
    prompt = ("Transcribe this audio clip exactly, in the language actually spoken (keep Hindi in Devanagari or "
              "Hinglish as spoken in Latin script, do not translate). One item per sentence, start_sec measured "
              "from the start of this clip. Do not summarise, do not add anything that is not said. If a part is "
              "unclear write [unclear] and set confidence low. If there is no speech return an empty list.")
    text, m = gemini([{"text": prompt}, {"inline_data": {"mime_type": "audio/mp3",
                                                         "data": base64.b64encode(open(mp3, "rb").read()).decode()}}],
                     SEG_SCHEMA)
    items = json.loads(text)
    return [{"start": round(offset + x["start_sec"], 2), "text": x["text"], "confidence": x["confidence"]}
            for x in items], m


def cmd_audio(a):
    engine = a.engine or ("whisper" if has_whisper() else "gemini")
    res = []
    for s, e in parse_ranges(a.ranges):
        try:
            src = download_section(a.id, s, e, "audio")
            wav = to_wav(src)
            if engine == "whisper":
                segs, lang = whisper_segments(wav, s, a.lang)
                res.append({"range": [s, e], "engine": "faster-whisper-small", "language": lang, "segments": segs})
            else:
                segs, m = gemini_audio(wav, s)
                res.append({"range": [s, e], "engine": m, "segments": segs,
                            "check": "Gemini output - the AI must check this against context before using"})
        except Exception as ex:
            res.append({"range": [s, e], "error": str(ex)[:300]})
    p = os.path.join(vdir(a.id), "audio.json")
    old = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else []
    json.dump(old + res, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    out(res)


# ---------------------------------------------------------------- visuals (layer 3)
def cmd_triggers(a):
    i = info(a.id)
    segs, _ = get_captions(a.id)
    hits = []
    for s in segs:
        low = s["text"].lower()
        w = next((p for p in POINTING if re.search(r"(^|\W)" + re.escape(p) + r"(\W|$)", low)), None)
        if w:
            hits.append({"t": round(s["start"] + 1.5, 1), "why": f'pointing: "{w}"', "text": s["text"]})
    for g in (find_gaps(a.id, segs, 12) if segs else []):
        hits.append({"t": round((g[0] + g[1]) / 2, 1), "why": f"silence {ts(g[0])}-{ts(g[1])}"})
    for c in i.get("chapters") or []:
        if DEMO_CHAPTER.search(c["title"]):
            span = c["end_time"] - c["start_time"]
            for k in range(1, min(4, int(span // 40) + 1) + 1):
                hits.append({"t": round(c["start_time"] + span * k / 5, 1), "why": f'chapter: {c["title"]}'})
    hits.sort(key=lambda h: h["t"])
    merged = []
    for h in hits:  # one frame per 8 seconds is enough
        if merged and h["t"] - merged[-1]["t"] < 8:
            merged[-1]["why"] += "; " + h["why"]; continue
        merged.append(h)
    picked = merged
    if len(merged) > a.max:  # spread picks across the whole video instead of the first minutes
        step = len(merged) / a.max
        picked = [merged[int(k * step)] for k in range(a.max)]
    out({"id": a.id, "count": len(merged), "triggers": picked})


def grab_frames(vid, times):
    d = vdir(vid)
    os.makedirs(os.path.join(d, "frames"), exist_ok=True)
    res = []
    for t in times:
        f = os.path.join(d, "frames", f"{vid}_{int(t * 10):06d}.jpg")
        if not os.path.exists(f):
            src = download_section(vid, max(0, t - 1), t + 2, "video")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "1", "-i", src, "-frames:v", "1",
                            "-q:v", "3", f], check=True)
            if not os.path.exists(f):  # clip shorter than expected
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-frames:v", "1", "-q:v", "3", f],
                               check=True)
        res.append({"t": t, "file": f})
    return res


def cmd_frames(a):
    times = [float(x) for x in a.at.split(",")]
    out(grab_frames(a.id, times))


LOOK_SCHEMA = {"type": "array", "items": {"type": "object", "properties": {
    "t": {"type": "number"}, "saw": {"type": "string"}, "on_screen_text": {"type": "string"},
    "matches_speech": {"type": "boolean"}, "confidence": {"type": "string", "enum": ["high", "medium", "low"]}},
    "required": ["t", "saw", "on_screen_text", "matches_speech", "confidence"]}}


def cmd_look(a):
    """Gemini reads frames in a fixed format. The AI checks the answer and may call again with --fix."""
    times = [float(x) for x in a.at.split(",")]
    frames = grab_frames(a.id, times)
    segs, _ = get_captions(a.id)
    parts = [{"text": (
        "You are checking frames from a YouTube video for a research tool. For EACH frame, in the given order, "
        "describe only what is actually visible: the app or screen, UI elements, what is selected or changing, "
        "diagrams, numbers. Copy on-screen text exactly as written (empty string if none). Never guess what is "
        "outside the frame. matches_speech says whether the frame fits what the speaker is saying around that "
        "time. Use confidence low when text is blurry or you are unsure.")}]
    for fr in frames:
        near = " ".join(s["text"] for s in segs if fr["t"] - 15 <= s["start"] <= fr["t"] + 8)
        parts.append({"text": f"Frame at t={fr['t']} seconds. Speech around it: {near or '(none)'}"})
        parts.append({"inline_data": {"mime_type": "image/jpeg",
                                      "data": base64.b64encode(open(fr["file"], "rb").read()).decode()}})
    log_p = os.path.join(vdir(a.id), "look.json")
    hist = json.load(open(log_p, encoding="utf-8")) if os.path.exists(log_p) else []
    if a.fix:
        prev = next((h for h in reversed(hist) if h["at"] == a.at), None)
        parts.append({"text": "Your previous answer was:\n" + json.dumps(prev["answer"] if prev else [], ensure_ascii=False)
                      + "\nA reviewer found these problems, look at the frames again and correct them, keep what "
                        "was right:\n" + a.fix})
    try:
        text, m = gemini(parts, LOOK_SCHEMA)
        ans = json.loads(text)
    except Exception as e:
        out({"error": str(e)[:300], "frames": frames, "note": "read these frames yourself"}); return
    hist.append({"at": a.at, "round": sum(1 for h in hist if h["at"] == a.at) + 1, "model": m, "answer": ans,
                 "fix": a.fix})
    json.dump(hist, open(log_p, "w", encoding="utf-8"), ensure_ascii=False)
    out({"model": m, "round": hist[-1]["round"], "frames": frames, "answer": ans})


WATCH_SCHEMA = {"type": "array", "items": {"type": "object", "properties": {
    "t": {"type": "number"}, "said": {"type": "string"}, "on_screen": {"type": "string"},
    "on_screen_text": {"type": "string"}, "confidence": {"type": "string", "enum": ["high", "medium", "low"]}},
    "required": ["t", "said", "on_screen", "on_screen_text", "confidence"]}}


def cmd_watch(a):
    """Backup when YouTube blocks this machine: Gemini watches the YouTube link itself (no download), window by window.
    Used when YouTube blocks yt-dlp. Every answer must be checked."""
    windows = parse_ranges(a.ranges)
    visual = a.visual
    res = []
    for s, e in windows:
        prompt = ("You are transcribing part of a YouTube video for a research tool. One item per sentence spoken. "
                  "t = seconds from the START OF THE VIDEO (not the clip). said = the exact words, in the language "
                  "spoken (Hindi in Devanagari, Hinglish as spoken), never translated or summarised. "
                  + ("on_screen = what is visible at that moment (app, UI, diagram, action). on_screen_text = text "
                     "on screen copied exactly, empty if none. " if visual else
                     "on_screen and on_screen_text = empty strings unless the speaker points at the screen. ")
                  + "Use [unclear] and confidence low for anything you cannot make out. Never invent content.")
        part = {"file_data": {"file_uri": f"https://www.youtube.com/watch?v={a.id}"},
                "video_metadata": {"start_offset": f"{int(s)}s", "end_offset": f"{int(e)}s"}}
        try:
            text, m = gemini([part, {"text": prompt}], WATCH_SCHEMA)
            items = json.loads(text)
            # Gemini's timestamps drift (seen 40 s off in testing). Flag anything outside the window,
            # and if real captions exist, snap each line to the caption it best matches.
            cap_p = os.path.join(vdir(a.id), "captions.json")
            caps = json.load(open(cap_p, encoding="utf-8"))["segments"] if os.path.exists(cap_p) else []
            for x in items:
                x["t_in_window"] = s - 5 <= float(x["t"]) <= e + 5
                if caps and x.get("said"):
                    words = set(re.findall(r"\w+", x["said"].lower()))
                    best, score = None, 0
                    for c in caps:
                        cw = set(re.findall(r"\w+", c["text"].lower()))
                        sc = len(words & cw) / (len(words) or 1)
                        if sc > score:
                            best, score = c, sc
                    if best and score >= 0.5:
                        x["t_caption"] = best["start"]
            bad = sum(1 for x in items if not x["t_in_window"])
            res.append({"range": [s, e], "model": m, "items": items,
                        "timestamp_warning": f"{bad} of {len(items)} items outside the window" if bad else None})
        except Exception as ex:
            res.append({"range": [s, e], "error": str(ex)[:300]})
        time.sleep(4)
    p = os.path.join(vdir(a.id), "watch.json")
    old = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else []
    json.dump(old + res, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    # also write a caption-style file so find / triggers / save-video keep working
    segs = [{"start": float(x["t"]), "end": float(x["t"]) + 3, "text": x["said"]}
            for r in old + res for x in r.get("items", []) if x.get("said")]
    segs.sort(key=lambda x: x["start"])
    if segs and not os.path.exists(os.path.join(vdir(a.id), "captions.json")):
        json.dump({"track": "gemini-watch (unchecked until reviewed)", "segments": segs},
                  open(os.path.join(vdir(a.id), "watch_captions.json"), "w", encoding="utf-8"), ensure_ascii=False)
    out(res)


# ---------------------------------------------------------------- comments + search inside
def cmd_comments(a):
    opts = {"getcomments": True, "extractor_args": {"youtube": {"max_comments": [str(a.n), str(a.n), "0", "0"],
                                                                "comment_sort": ["top"]}}}
    with ydl(opts) as y:
        try:
            i = retry(lambda: y.extract_info(f"https://www.youtube.com/watch?v={a.id}", download=False),
                      tries=2, label="comments")
        except Exception as e:
            out({"error": str(e)[:200]}); return
    cs = sorted(i.get("comments") or [], key=lambda c: -(c.get("like_count") or 0))[:a.n]
    res = [{"likes": c.get("like_count"), "author_is_creator": c.get("author_is_uploader"),
            "text": (c.get("text") or "")[:500]} for c in cs]
    json.dump(res, open(os.path.join(vdir(a.id), "comments.json"), "w", encoding="utf-8"), ensure_ascii=False)
    out(res)


def cmd_find(a):
    segs, _ = get_captions(a.id)
    q = a.phrase.lower()
    res = []
    for k, s in enumerate(segs):
        if q in s["text"].lower():
            ctx = " ".join(x["text"] for x in segs[max(0, k - 2):k + 3])
            res.append({"t": ts(s["start"]), "link": link(a.id, s["start"]), "context": ctx})
    out(res)


# ---------------------------------------------------------------- Obsidian vault
def slug(t):
    t = re.sub(r"[\\/:*?\"<>|#^\[\]]", "", t)
    return re.sub(r"\s+", " ", t).strip()[:80]


def ensure_vault():
    for sub in ["Videos", "Runs", "attachments"]:
        os.makedirs(os.path.join(VAULT, sub), exist_ok=True)
    home = os.path.join(VAULT, "Home.md")
    if not os.path.exists(home):
        open(home, "w", encoding="utf-8").write(HOME_NOTE)


def run_name(title):
    return f"{today()} {slug(title)}"


HOME_NOTE = """# Research

Notes made by the **look at this** skill.

- **Runs/** one note per research run: the ask, the findings, links to every video
- **Videos/** one note per video: metadata, insights with timestamp links, frames, full transcript
- **attachments/** frames grabbed from videos

Every insight says which layer it came from (caption, audio or visual) and how sure it is.
"""


def video_note_name(i):
    return f"{slug(i['title'])} ({i['id']})"


def cmd_save_video(a):
    ensure_vault()
    i = info(a.id)
    segs, track = get_captions(a.id)
    d = vdir(a.id)
    insights = open(a.insights, encoding="utf-8").read().strip() if a.insights else ""
    att = os.path.join(VAULT, "attachments", a.id)
    frames_md = []
    look = json.load(open(os.path.join(d, "look.json"), encoding="utf-8")) if os.path.exists(os.path.join(d, "look.json")) else []
    fdir = os.path.join(d, "frames")
    if os.path.isdir(fdir):
        os.makedirs(att, exist_ok=True)
        for f in sorted(os.listdir(fdir)):
            shutil.copy2(os.path.join(fdir, f), os.path.join(att, f))
            t = int(f.rsplit("_", 1)[1].split(".")[0]) / 10
            frames_md.append(f"- [{ts(t)}]({link(a.id, t)})\n  ![[{f}|420]]")
    audio = json.load(open(os.path.join(d, "audio.json"), encoding="utf-8")) if os.path.exists(os.path.join(d, "audio.json")) else []
    v, l = i.get("view_count") or 0, i.get("like_count")
    manual, orig = caption_tracks(i)
    fm = ["---", f"title: \"{i['title'].replace(chr(34), '')}\"", f"channel: \"{(i.get('channel') or '').replace(chr(34), '')}\"",
          f"url: {link(a.id, 0)}", f"video_id: {a.id}", f"published: {i.get('upload_date')}",
          f"length: \"{ts(i.get('duration') or 0)}\"", f"views: {v}", f"likes: {l}",
          f"likes_per_1k: {round(l * 1000 / v, 1) if l and v else 'null'}", f"language: {i.get('language')}",
          f"caption_track: \"{track or 'none'}\"", f"researched: {today()}",
          f"runs: [\"[[{run_name(a.run)}]]\"]" if a.run else "runs: []", "tags: [look-at-this, video]", "---"]
    body = [f"# {i['title']}", "", f"**{i.get('channel')}** · {ts(i.get('duration') or 0)} · {v:,} views · "
            f"[watch]({link(a.id, 0)})", ""]
    if a.run:
        body += [f"Part of [[{run_name(a.run)}]]", ""]
    body += ["## Insights", "", insights or "_none yet_", ""]
    if i.get("chapters"):
        body += ["## Chapters", ""] + [f"- [{ts(c['start_time'])}]({link(a.id, c['start_time'])}) {c['title']}"
                                       for c in i["chapters"]] + [""]
    if frames_md:
        body += ["## Frames read (layer 3)", ""] + frames_md + [""]
        if look:
            body += ["> [!note]- Gemini frame readings (checked by the AI)"]
            for h in look:
                for x in h["answer"]:
                    body.append(f"> - {ts(x['t'])} (round {h['round']}, {x['confidence']}): {x['saw']}"
                                + (f" | text: {x['on_screen_text']}" if x['on_screen_text'] else ""))
            body.append("")
    if audio:
        body += ["> [!note]- Audio transcripts for caption gaps (layer 2)"]
        for r in audio:
            for s in r.get("segments", []):
                body.append(f"> - [{ts(s['start'])}]({link(a.id, s['start'])}) {s['text']}")
        body.append("")
    if segs:
        body += [f"> [!quote]- Full transcript ({track})"] + \
                [f"> [{ts(s['start'])}]({link(a.id, s['start'])}) {s['text']}  " for s in segs] + [""]
    p = os.path.join(VAULT, "Videos", video_note_name(i) + ".md")
    open(p, "w", encoding="utf-8").write("\n".join(fm + [""] + body))
    print(json.dumps({"note": p}, ensure_ascii=False))


def cmd_save_run(a):
    ensure_vault()
    ids = [x for x in a.ids.split(",") if x]
    summary = open(a.summary, encoding="utf-8").read().strip() if a.summary else ""
    vids = []
    for vid in ids:
        try:
            vids.append(f"- [[{video_note_name(info(vid))}]]")
        except Exception:
            vids.append(f"- {vid}")
    fm = ["---", f"title: \"{a.title.replace(chr(34), '')}\"", f"date: {today()}",
          f"mode: {a.mode}", f"videos: {len(ids)}", "tags: [look-at-this, run]", "---"]
    body = [f"# {a.title}", "", f"**Ask:** {a.ask}", "", "## Findings", "", summary, "", "## Videos", ""] + vids
    p = os.path.join(VAULT, "Runs", run_name(a.title) + ".md")
    open(p, "w", encoding="utf-8").write("\n".join(fm + [""] + body))
    print(json.dumps({"note": p}, ensure_ascii=False))


def cmd_import_pending(a):
    """Merge a Research folder made on another machine into this vault. Never overwrites a newer note."""
    ensure_vault()
    moved = []
    for base, _, files in os.walk(a.folder):
        rel = os.path.relpath(base, a.folder)
        for f in files:
            dst_dir = os.path.join(VAULT, rel) if rel != "." else VAULT
            os.makedirs(dst_dir, exist_ok=True)
            src, dst = os.path.join(base, f), os.path.join(dst_dir, f)
            if os.path.exists(dst) and os.path.getmtime(dst) >= os.path.getmtime(src):
                continue
            shutil.copy2(src, dst); moved.append(os.path.relpath(dst, VAULT))
    out({"imported": moved})


# ---------------------------------------------------------------- setup check
def cmd_doctor(a):
    """Plain-language setup check. Never prints the key."""
    import importlib.util
    rows = []

    def add(name, ok, fix, needed=True):
        rows.append({"check": name, "ok": bool(ok), "needed": needed, **({} if ok else {"fix": fix})})
    add("Python 3.9 or newer", sys.version_info >= (3, 9), "install a newer Python from python.org")
    add("yt-dlp", importlib.util.find_spec("yt_dlp"), "pip install -U yt-dlp")
    add("ffmpeg (frames and audio)", shutil.which("ffmpeg"), "Mac: brew install ffmpeg. Windows: winget install ffmpeg. "
        "Linux: apt install ffmpeg", False)
    try:
        urllib.request.urlopen("https://www.youtube.com/generate_204", timeout=15)
        yt = True
    except Exception:
        yt = False
    add("YouTube reachable", yt, "network blocked here. In Claude, check the network access setting for code execution")
    add("faster-whisper (offline audio)", has_whisper(), "optional: pip install faster-whisper", False)
    key = os.environ.get("GEMINI_API_KEY")
    good, why = False, "no key found. Free key: https://aistudio.google.com/apikey, then put it in config.env"
    if key:
        try:
            urllib.request.urlopen(urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models",
                                                          headers={"x-goog-api-key": key}), timeout=20)
            good = True
        except urllib.error.HTTPError as e:
            why = f"Google refused the key (error {e.code}). Copy it again, or make a new one"
        except Exception:
            why = "key found, but Google could not be reached from here"
    add("Gemini key (visuals and watch)", good, why, False)
    ready = all(r["ok"] for r in rows if r["needed"])
    out({"ready": ready, "home": ROOT, "notes": VAULT, "checks": rows,
         "summary": ("Everything works." if ready and good else "Captions research works. Add a Gemini key for on-screen reading."
                     if ready else "Fix the failed checks marked needed.")})


def main():
    p = argparse.ArgumentParser(description="look at this - YouTube research engine")
    s = p.add_subparsers(dest="cmd", required=True)
    x = s.add_parser("doctor"); x.set_defaults(f=cmd_doctor)
    x = s.add_parser("suggest"); x.add_argument("query"); x.add_argument("--hl", default="en"); x.set_defaults(f=cmd_suggest)
    x = s.add_parser("search"); x.add_argument("queries", nargs="+"); x.add_argument("--n", type=int, default=8); x.set_defaults(f=cmd_search)
    x = s.add_parser("meta"); x.add_argument("ids", nargs="+", type=video_id); x.set_defaults(f=cmd_meta)
    x = s.add_parser("captions"); x.add_argument("id", type=video_id); x.add_argument("--lang"); x.add_argument("--quiet", action="store_true"); x.set_defaults(f=cmd_captions)
    x = s.add_parser("gaps"); x.add_argument("id", type=video_id); x.add_argument("--min", type=int, default=20); x.set_defaults(f=cmd_gaps)
    x = s.add_parser("audio"); x.add_argument("id", type=video_id); x.add_argument("--ranges", required=True)
    x.add_argument("--engine", choices=["whisper", "gemini"]); x.add_argument("--lang"); x.set_defaults(f=cmd_audio)
    x = s.add_parser("triggers"); x.add_argument("id", type=video_id); x.add_argument("--max", type=int, default=12); x.set_defaults(f=cmd_triggers)
    x = s.add_parser("frames"); x.add_argument("id", type=video_id); x.add_argument("--at", required=True); x.set_defaults(f=cmd_frames)
    x = s.add_parser("look"); x.add_argument("id", type=video_id); x.add_argument("--at", required=True); x.add_argument("--fix"); x.set_defaults(f=cmd_look)
    x = s.add_parser("watch"); x.add_argument("id", type=video_id); x.add_argument("--ranges", required=True)
    x.add_argument("--visual", action="store_true"); x.set_defaults(f=cmd_watch)
    x = s.add_parser("comments"); x.add_argument("id", type=video_id); x.add_argument("--n", type=int, default=40); x.set_defaults(f=cmd_comments)
    x = s.add_parser("find"); x.add_argument("id", type=video_id); x.add_argument("phrase"); x.set_defaults(f=cmd_find)
    x = s.add_parser("save-video"); x.add_argument("id", type=video_id); x.add_argument("--insights"); x.add_argument("--run"); x.set_defaults(f=cmd_save_video)
    x = s.add_parser("save-run"); x.add_argument("--title", required=True); x.add_argument("--ask", required=True)
    x.add_argument("--ids", required=True); x.add_argument("--summary"); x.add_argument("--mode", default="local"); x.set_defaults(f=cmd_save_run)
    x = s.add_parser("import-pending"); x.add_argument("folder"); x.set_defaults(f=cmd_import_pending)
    a = p.parse_args()
    try:
        a.f(a)
    except ImportError as e:
        out({"error": f"missing Python package: {e.name}", "fix": "run: python3 -m pip install -U yt-dlp"}); sys.exit(1)
    except Exception as e:
        blocked = is_blocked(str(e))
        out({"error": "YouTube blocked this machine" if blocked else str(e)[:300],
             "fix": "Use `watch` (needs a Gemini key), or run this on your own computer" if blocked
             else "Run `doctor` to check the setup, or try another video"}); sys.exit(1)


if __name__ == "__main__":
    main()
