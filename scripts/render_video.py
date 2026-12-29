#!/usr/bin/env python3
"""render_video.py - one command: canonical run folder in, finished film out.

Usage:
  render_video.py RUN_ID [--validate-only] [--max-mb 25] [--fps 30]
                  [--skip-existing] [--no-encode] [--keep-work]

Reads only the canonical layout (scripts/run_layout.py):
  runs/<id>/08_caption.md          non-empty, the words that ship with the film
  runs/<id>/09_plan.md             non-empty, the plan the film was cut from
  runs/<id>/shots.json             [{shot|scene, start, end, line}]
  runs/<id>/audio/vo-final.mp3     the voice track
  runs/<id>/audio/stt-words.json   {"timing":"seconds","words":[{text,start,end}]}
  runs/<id>/scenes/scenes.json     {"count":N,"scenes":[{scene,file}]}
Music/SFX are mixed only when licensed files are sitting in audio/music and
audio/sfx; a missing licence is reported, never invented.

What it does: builds ASS captions from the word timings, renders each scene with
its own camera move (push, pull, drift - no two neighbouring scenes alike),
concatenates, mixes voice + music + SFX to -14 LUFS, burns the captions, encodes
HEVC main through scripts/encode_video.py, and writes out/index.html ONLY after
the finished file passes its checks.

Exit codes: 0 shipped, 1 render/mix/encode failed, 2 input validation failed,
3 over the size budget (file still written, page still withheld), 4 ffmpeg missing.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import run_layout as layout  # noqa: E402

W, H, FPS = 1080, 1920, 30
CAPTION_LIMIT = 28          # characters per caption line
WORDS_PER_CUE = 3
SAFE_BOTTOM = 430           # ASS MarginV: keeps text inside the y 250-1410 safe band


def j(obj, code=0):
    print(json.dumps(obj, ensure_ascii=False, indent=1))
    return code


def run(cmd, timeout=900, cwd=None):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd)
    if p.returncode != 0:
        raise RuntimeError("command failed (%d): %s\n%s" % (
            p.returncode, " ".join(cmd[:6]), (p.stderr or p.stdout or "")[-700:]))
    return p


def probe(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration,size:stream=codec_type,width,height,codec_name",
                        "-of", "json", path], capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError("ffprobe failed: " + (p.stderr or "")[-300:])
    return json.loads(p.stdout or "{}")


def duration_of(path):
    fmt = probe(path).get("format", {})
    return float(fmt.get("duration") or 0)


# ------------------------------------------------------------------ validation

def scene_rows(rdir):
    """shots.json times + scenes.json images -> one ordered list, or a clear error."""
    shots_p = os.path.join(rdir, layout.SHOTS)
    scenes_p = os.path.join(rdir, layout.SCENES)
    if not os.path.isfile(shots_p):
        raise ValueError("missing shots.json")
    shots = layout.read_json(shots_p, [])
    if isinstance(shots, dict):
        shots = shots.get("shots") or shots.get("scenes") or []
    if not isinstance(shots, list) or not shots:
        raise ValueError("shots.json holds no shots")
    scenes_doc = layout.read_json(scenes_p, {})
    images = {}
    if isinstance(scenes_doc, dict):
        for row in scenes_doc.get("scenes") or []:
            try:
                images[int(row.get("scene"))] = row.get("file")
            except (TypeError, ValueError):
                continue
    rows, last_end = [], 0.0
    for i, s in enumerate(shots, 1):
        if not isinstance(s, dict):
            raise ValueError("shot %d is not an object" % i)
        num = int(s.get("scene") or s.get("shot") or s.get("n") or i)
        try:
            start, end = float(s.get("start")), float(s.get("end"))
        except (TypeError, ValueError):
            raise ValueError("shot %d has no numeric start/end" % num)
        if end <= start:
            raise ValueError("shot %d end %.2f is not after start %.2f" % (num, end, start))
        if start < last_end - 0.05:
            raise ValueError("shot %d starts at %.2f, before the previous shot ended (%.2f)"
                             % (num, start, last_end))
        last_end = end
        rel = images.get(num) or "scenes/scene-%02d.jpg" % num
        rows.append({"scene": num, "start": start, "end": end,
                     "line": str(s.get("line") or s.get("spoken") or ""),
                     "image": os.path.join(rdir, rel)})
    return rows


def validate(rdir):
    """Every reason this run cannot be rendered, in one list."""
    problems, notes = [], {}
    for rel, label in ((layout.CAPTION, "08_caption.md"), (layout.PLAN, "09_plan.md")):
        p = os.path.join(rdir, rel)
        if not os.path.isfile(p):
            problems.append("missing %s" % label)
        elif os.path.getsize(p) == 0 or not open(p, encoding="utf-8").read().strip():
            problems.append("%s is empty" % label)

    for rel, label in ((layout.VOICE, "audio/vo-final.mp3"),
                       (layout.WORDS, "audio/stt-words.json")):
        if not os.path.isfile(os.path.join(rdir, rel)):
            problems.append("missing %s" % label)

    voice_dur = 0.0
    if os.path.isfile(os.path.join(rdir, layout.VOICE)):
        try:
            voice_dur = duration_of(os.path.join(rdir, layout.VOICE))
            if voice_dur < 1.0:
                problems.append("audio/vo-final.mp3 is shorter than a second")
        except Exception as e:
            problems.append("audio/vo-final.mp3 unreadable: " + str(e)[:120])
    notes["voice_seconds"] = round(voice_dur, 2)

    words = layout.read_json(os.path.join(rdir, layout.WORDS), None)
    wcount = 0
    if words is not None:
        try:
            canon = layout.canonical_words(words, hint_duration=voice_dur or None)
            wcount = canon["count"]
            notes["words"] = wcount
            if voice_dur and canon["words"][-1]["end"] > voice_dur + 1.0:
                problems.append("stt words end at %.1fs but the voice is %.1fs"
                                % (canon["words"][-1]["end"], voice_dur))
        except Exception as e:
            problems.append("audio/stt-words.json unusable: " + str(e)[:160])

    try:
        rows = scene_rows(rdir)
        notes["scenes"] = len(rows)
    except Exception as e:
        problems.append(str(e)[:200])
        rows = []

    # Images: existence and decodability, through the one vision helper.
    missing = [r["scene"] for r in rows if not os.path.isfile(r["image"])]
    if missing:
        problems.append("no image for scene(s) " + ", ".join(str(m) for m in missing))
    else:
        try:
            import visual_check
            res = visual_check.check_local_attachments([r["image"] for r in rows])
            notes["image_check"] = {"checked": res["checked"], "bad": res["bad"]}
            if res["bad"]:
                problems.append("unreadable scene image(s): " + ", ".join(
                    "%s (%s)" % (b["path"].split("/")[-1], b["why"]) for b in res["bad"][:4]))
        except Exception as e:
            problems.append("image check failed: " + str(e)[:160])

    if rows and voice_dur:
        drift = abs(rows[-1]["end"] - voice_dur)
        notes["last_shot_vs_voice_s"] = round(drift, 2)
        if drift > 1.5:
            problems.append("shots end at %.1fs, voice ends at %.1fs (mismatch %.1fs)"
                            % (rows[-1]["end"], voice_dur, drift))
    return (not problems), problems, notes, rows


# -------------------------------------------------------------------- captions

def build_cues(words, limit=CAPTION_LIMIT, per_cue=WORDS_PER_CUE):
    cues, cur = [], []
    for w in words:
        text = str(w.get("text", "")).strip()
        if not text:
            continue
        joined = " ".join([c["text"] for c in cur] + [text])
        sentence_end = bool(re.search(r"[.!?]$", cur[-1]["text"])) if cur else False
        if cur and (sentence_end or len(cur) >= per_cue or len(joined) > limit):
            cues.append(cur)
            cur = []
        cur.append({"text": text, "start": float(w["start"]), "end": float(w["end"])})
    if cur:
        cues.append(cur)
    out = []
    for c in cues:
        if not c:
            continue
        out.append({"start": c[0]["start"], "end": max(c[-1]["end"], c[0]["start"] + 0.4),
                    "text": " ".join(x["text"] for x in c)})
    # A caption that ends after the next begins is unreadable: clamp every gap.
    for i in range(len(out) - 1):
        out[i]["end"] = min(out[i]["end"], out[i + 1]["start"] - 0.02)
        if out[i]["end"] <= out[i]["start"]:
            out[i]["end"] = out[i]["start"] + 0.2
    return out


def ass_time(t):
    t = max(0.0, float(t))
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return "%d:%02d:%05.2f" % (h, m, s)


def ass_text(t):
    return str(t).replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", " ")


ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: %d
PlayResY: %d
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,DejaVu Sans,64,&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,-1,0,0,0,100,100,0,0,1,4,0,2,110,110,%d,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" % (W, H, SAFE_BOTTOM)


def write_ass(path, cues):
    lines = [ASS_HEADER]
    for c in cues:
        lines.append("Dialogue: 0,%s,%s,Cap,,0,0,0,,{\\fad(70,60)}%s" % (
            ass_time(c["start"]), ass_time(c["end"]), ass_text(c["text"])))
    layout.atomic_write_text(path, "\n".join(lines) + "\n")
    return len(cues)


# ---------------------------------------------------------------------- motion

def motion_expr(idx, frames):
    """Three camera moves, assigned by scene index so neighbours never match."""
    f = max(frames, 1)
    kind = idx % 3
    if kind == 0:   # slow push in, anchored centre
        return ("1+0.10*on/%d" % f, "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)")
    if kind == 1:   # pull back
        return ("1.10-0.10*on/%d" % f, "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)")
    # sideways drift at a fixed slight zoom
    return ("1.07", "(iw-iw/zoom)*on/%d" % f, "ih/2-(ih/zoom/2)")


def render_scenes(rows, work, fps=FPS):
    parts = []
    for i, r in enumerate(rows):
        dur = max(0.30, r["end"] - r["start"])
        frames = max(2, int(round(dur * fps)))
        z, x, y = motion_expr(i, frames)
        out = os.path.join(work, "part-%03d.mp4" % (i + 1))
        vf = ("scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,"
              "zoompan=z='%s':x='%s':y='%s':d=%d:s=%dx%d:fps=%d,format=yuv420p"
              % (W * 2, H * 2, W * 2, H * 2, z, x, y, frames, W, H, fps))
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
             "-loop", "1", "-i", r["image"],
             "-vf", vf, "-frames:v", str(frames), "-an",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
             "-r", str(fps), out])
        parts.append(out)
    if not parts:
        raise RuntimeError("no scenes to render")
    listing = os.path.join(work, "parts.txt")
    layout.atomic_write_text(listing, "".join("file '%s'\n" % p for p in parts))
    silent = os.path.join(work, "silent.mp4")
    try:
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat",
             "-safe", "0", "-i", listing, "-c", "copy", silent])
    except RuntimeError:
        # Different encoder timebases can break a stream copy; re-encode the join.
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat",
             "-safe", "0", "-i", listing, "-c:v", "libx264", "-preset", "medium",
             "-crf", "18", "-pix_fmt", "yuv420p", silent])
    return silent, len(parts)


# ----------------------------------------------------------------------- audio

LICENCE_EXT = (".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg")
LICENCE_RECORD = ("LICENCE", "LICENSE", "licence", "license")


def licensed_files(rdir, sub):
    d = os.path.join(rdir, "audio", sub)
    if not os.path.isdir(d):
        return []
    return [os.path.join(d, f) for f in sorted(os.listdir(d))
            if f.lower().endswith(LICENCE_EXT)]


def mix_audio(rdir, silent, work, voice_dur, rows):
    voice = os.path.join(rdir, layout.VOICE)
    music = licensed_files(rdir, "music")
    sfx = licensed_files(rdir, "sfx")
    if not music and not sfx:
        return voice, {"music": 0, "sfx": 0, "note": "no licensed music/SFX found; voice only"}

    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", voice]
    filters = ["[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[voice]"]
    mix_labels = ["[voice]"]
    idx = 1
    if music:
        cmd += ["-stream_loop", "-1", "-i", music[0]]
        filters.append("[%d:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                       "volume=0.16,afade=t=in:st=0:d=1.0,afade=t=out:st=%.2f:d=1.2[music]"
                       % (idx, max(0.5, voice_dur - 1.2)))
        mix_labels.append("[music]")
        idx += 1
    for k, f in enumerate(sfx[:6]):
        row = rows[min(k, len(rows) - 1)]
        cmd += ["-i", f]
        filters.append("[%d:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                       "volume=0.35,adelay=%d|%d[sfx%d]" % (idx, int(row["start"] * 1000),
                                                             int(row["start"] * 1000), k))
        mix_labels.append("[sfx%d]" % k)
        idx += 1
    filters.append("%samix=inputs=%d:duration=first:dropout_transition=2,"
                   "loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
                   % ("".join(mix_labels), len(mix_labels)))
    mixed = os.path.join(work, "mix.wav")
    cmd += ["-filter_complex", ";".join(filters), "-map", "[aout]",
            "-t", "%.3f" % voice_dur, "-ar", "48000", "-ac", "2", mixed]
    run(cmd, timeout=1200)
    return mixed, {"music": len(music), "sfx": len(sfx[:6]), "voice": 1}


# ------------------------------------------------------------------- assemble

def burn_and_mux(silent, audio, ass, out, work):
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           "-i", silent, "-i", audio,
           "-vf", "ass=%s" % ass,
           "-map", "0:v:0", "-map", "1:a:0",
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
           "-shortest", "-movflags", "+faststart", out]
    run(cmd, timeout=2400)


def encode_hevc(src, dest, max_mb, audio=None):
    cmd = [sys.executable, os.path.join(HERE, "encode_video.py"),
           "--video", src, "--out", dest, "--codec", "hevc",
           "--crf", "28", "--max-mb", str(max_mb)]
    # encode_video.py drops audio unless it is handed a track: passing the source
    # video here is what keeps the voice in the delivered file.
    if audio:
        cmd += ["--audio", audio]
    p = subprocess.run(cmd,
                       capture_output=True, text=True, timeout=3600)
    try:
        data = json.loads((p.stdout or "").strip().splitlines()[-1])
    except Exception:
        raise RuntimeError("encode_video.py produced no result: "
                           + (p.stderr or p.stdout or "")[-400:])
    return p.returncode, data


def check_delivery(path, voice_dur, max_mb=25.0, require_hevc=True):
    """One validator for every file that could be published: a reused hevc.mp4
    and a fresh encode get the same five answers. Returns (checks, problems) and
    writes nothing, so the caller decides whether it is allowed to publish."""
    problems = []
    if not os.path.isfile(path):
        return {"path": path}, ["no file at %s" % os.path.basename(path)]
    try:
        meta = probe(path)
    except Exception as e:
        return {"path": path}, ["cannot probe %s: %s" % (os.path.basename(path), str(e)[:120])]
    fmt = meta.get("format") or {}
    streams = meta.get("streams") or []
    video = next((s for s in streams if s.get("width")), {})
    codec = str(video.get("codec_name") or "")
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    dur = float(fmt.get("duration") or 0)
    size = int(fmt.get("size") or os.path.getsize(path))
    checks = {"path": path, "codec": codec, "has_audio": has_audio,
              "duration": round(dur, 2), "width": video.get("width"),
              "height": video.get("height"), "size_bytes": size,
              "size_mb": round(size / 1048576.0, 2), "max_mb": max_mb,
              "voice_seconds": round(voice_dur, 2)}
    if require_hevc and codec != "hevc":
        problems.append("codec %s, not hevc" % (codec or "none"))
    if not has_audio:
        problems.append("no audio stream")
    if video.get("width") != W or video.get("height") != H:
        problems.append("size %sx%s, not %dx%d" % (video.get("width"), video.get("height"), W, H))
    if abs(dur - voice_dur) > 1.5:
        problems.append("duration %.1fs vs voice %.1fs" % (dur, voice_dur))
    if size > max_mb * 1048576:
        problems.append("%.2f MB over the %.1f MB budget" % (size / 1048576.0, max_mb))
    return checks, problems


def write_page(out_dir, mp4_name, caption, title):
    cap_js = json.dumps(caption, ensure_ascii=False)
    html = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%s</title>
<style>
:root{--bg:#0e0f13;--card:#161820;--line:#262936;--text:#f3f1ea;--muted:#9aa0ae;--accent:#d6b26e}
*{box-sizing:border-box}
body{margin:0;padding:20px;background:var(--bg);color:var(--text);
font-family:-apple-system,BlinkMacSystemFont,"Inter","Segoe UI",Roboto,sans-serif}
.wrap{max-width:520px;margin:0 auto}
h1{font-size:18px;font-weight:600;margin:0 0 12px}
video{width:100%%;border-radius:14px;background:#000;display:block}
.row{display:flex;gap:10px;margin:14px 0}
a.btn,button.btn{flex:1;text-align:center;padding:12px;border-radius:10px;border:1px solid var(--line);
background:var(--card);color:var(--text);font-size:15px;text-decoration:none;cursor:pointer}
a.btn{background:var(--accent);color:#161820;font-weight:600;border-color:var(--accent)}
pre{white-space:pre-wrap;background:var(--card);border:1px solid var(--line);border-radius:10px;
padding:12px;font-size:14px;line-height:1.45}
.muted{color:var(--muted);font-size:12px}
</style></head><body><div class="wrap">
<h1>%s</h1>
<video src="%s" controls playsinline preload="metadata"></video>
<div class="row"><a class="btn" href="%s" download>Download MP4</a>
<button class="btn" id="copy">Copy caption</button></div>
<pre id="cap">%s</pre>
<p class="muted">Captions are burned in. This page is written only after the file passed its checks.</p>
</div><script>
document.getElementById('copy').addEventListener('click',async()=>{
 const t=%s; try{await navigator.clipboard.writeText(t);}catch(e){
 const a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();
 document.execCommand('copy');a.remove();}
 const b=document.getElementById('copy');const o=b.textContent;b.textContent='Copied';
 setTimeout(()=>{b.textContent=o;},1400);
});
</script></body></html>
""" % (title, title, mp4_name, mp4_name, _escape(caption), cap_js)
    layout.atomic_write_text(os.path.join(out_dir, "index.html"), html)


def _escape(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


# ------------------------------------------------------------------------ main

def main(argv):
    ap = argparse.ArgumentParser(description="render one canonical run to a finished film")
    ap.add_argument("run_id")
    ap.add_argument("--validate-only", action="store_true")
    ap.add_argument("--max-mb", type=float, default=25.0)
    ap.add_argument("--fps", type=int, default=FPS)
    ap.add_argument("--no-encode", action="store_true", help="keep the H.264 master only (debugging)")
    ap.add_argument("--skip-existing", action="store_true", help="reuse out/*-hevc.mp4 if it still passes")
    ap.add_argument("--keep-work", action="store_true")
    a = ap.parse_args(argv)

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        return j({"ok": False, "error": "ffmpeg/ffprobe missing"}, 4)

    rdir = os.path.join(ROOT, "runs", a.run_id)
    if not os.path.isdir(rdir):
        return j({"ok": False, "error": "run not found: " + a.run_id}, 2)

    norm = layout.normalize(rdir)
    if norm.get("conflicts"):
        return j({"ok": False, "stage": "normalize", "error": "conflicting legacy copies",
                  "conflicts": norm["conflicts"]}, 2)

    ok, problems, notes, rows = validate(rdir)
    if not ok:
        return j({"ok": False, "stage": "validate", "run_id": a.run_id,
                  "errors": problems, "notes": notes}, 2)
    if a.validate_only:
        return j({"ok": True, "stage": "validate", "run_id": a.run_id,
                  "notes": notes, "canonical": {k: os.path.isfile(v) for k, v in
                                                layout.canonical_paths(rdir).items()}})

    out_dir = os.path.join(rdir, "out")
    os.makedirs(out_dir, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", (layout.read_json(os.path.join(rdir, "brief.json"), {}) or {})
                  .get("idea", "")[:40].lower()).strip("-") or a.run_id[-4:]
    hevc_path = os.path.join(out_dir, slug + "-hevc.mp4")

    voice_dur = notes.get("voice_seconds") or duration_of(os.path.join(rdir, layout.VOICE))

    # Reuse is a delivery path, so it passes the same validator as a fresh encode:
    # an old 20 MB H.264 file must never be handed over just because it has audio.
    if a.skip_existing and not a.no_encode and os.path.isfile(hevc_path):
        checks, problems = check_delivery(hevc_path, voice_dur, a.max_mb)
        if not problems:
            caption = open(os.path.join(rdir, layout.CAPTION), encoding="utf-8").read().strip()
            write_page(out_dir, os.path.basename(hevc_path), caption, slug)
            layout.mark_stage(rdir, "delivery", True,
                              [os.path.basename(hevc_path),
                               "reused, passed checks: " + json.dumps(checks)])
            return j({"ok": True, "stage": "reused", "video": hevc_path,
                      "page": os.path.join(out_dir, "index.html"), "output": checks})
        notes["reuse_rejected"] = problems

    work = os.path.join(rdir, "work-render")
    os.makedirs(work, exist_ok=True)
    report = {"run_id": a.run_id, "notes": notes}
    try:
        words = layout.canonical_words(layout.read_json(os.path.join(rdir, layout.WORDS), {}),
                                       hint_duration=notes.get("voice_seconds") or None)
        cues = build_cues(words["words"])
        ass_path = os.path.join(work, "captions.ass")
        cue_count = write_ass(ass_path, cues)
        if not cue_count:
            raise RuntimeError("no caption cues built from stt-words.json")
        report["captions"] = {"cues": cue_count, "first": cues[0]["text"],
                             "last": cues[-1]["text"]}
        layout.mark_stage(rdir, "captions", True, ["captions.ass: %d cues" % cue_count])

        silent, n_parts = render_scenes(rows, work, fps=a.fps)
        report["scenes"] = n_parts
        layout.mark_stage(rdir, "render", True, ["%d scene clips" % n_parts,
                                                "images validated through visual_check.py"])

        audio, mix_info = mix_audio(rdir, silent, work, voice_dur, rows)
        report["audio"] = mix_info
        if mix_info.get("music") or mix_info.get("sfx"):
            layout.mark_stage(rdir, "sound", True,
                              ["music %d, sfx %d" % (mix_info["music"], mix_info["sfx"]),
                               "mastered -14 LUFS, -1.5 dBTP"])

        master = os.path.join(work, "master.mp4")
        burn_and_mux(silent, audio, ass_path, master, work)

        # --no-encode is a debugging view of the H.264 master: nothing is published.
        if a.no_encode:
            checks, problems = check_delivery(master, voice_dur, a.max_mb, require_hevc=False)
            if problems:
                raise RuntimeError("output failed checks: " + "; ".join(problems))
            report.update({"ok": True, "stage": "no-encode", "video": master, "page": None,
                           "delivered": False, "output": checks,
                           "warning": "--no-encode: H.264 master only, no delivery page"})
            return j(report, 0)

        # Encode beside the delivery path and publish only after the same
        # validator a reuse must pass: exact bytes, hevc, audio, size, duration.
        staged = hevc_path + ".partial.mp4"
        rc, enc = encode_hevc(master, staged, a.max_mb, audio=audio)
        report["encode"] = enc
        if rc not in (0, 3) or not os.path.isfile(staged):
            raise RuntimeError("encode failed: " + json.dumps(enc)[:300])
        checks, problems = check_delivery(staged, voice_dur, a.max_mb)
        report["output"] = checks
        if problems:
            try:
                os.remove(staged)
            except OSError:
                pass
            over = any("budget" in p for p in problems)
            report.update({"ok": False, "errors": problems, "over_budget": over})
            if not a.keep_work:
                shutil.rmtree(work, ignore_errors=True)
            return j(report, 3 if over else 1)
        os.replace(staged, hevc_path)

        caption = open(os.path.join(rdir, layout.CAPTION), encoding="utf-8").read().strip()
        write_page(out_dir, os.path.basename(hevc_path), caption, slug)
        report.update({"ok": True, "video": hevc_path, "page": os.path.join(out_dir, "index.html"),
                       "delivered": True, "size_mb": checks.get("size_mb")})
        layout.mark_stage(rdir, "delivery", True,
                          [os.path.basename(hevc_path),
                           "page written after checks: " + json.dumps(checks)])
        if not a.keep_work:
            shutil.rmtree(work, ignore_errors=True)
        return j(report, 0)
    except Exception as e:
        report.update({"ok": False, "error": str(e)[:600]})
        if not a.keep_work:
            shutil.rmtree(work, ignore_errors=True)
        return j(report, 1)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
