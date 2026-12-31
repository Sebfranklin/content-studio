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
                     "motion": str(s.get("motion") or ""),
                     "anchor": s.get("anchor"),
                     "image": os.path.join(rdir, rel)})
    return rows


# --------------------------------------------------------------- gate helpers
CADENCE_MIN, CADENCE_MAX, CADENCE_WINDOW = 40.0, 60.0, 80.0
LUFS_TARGET, LUFS_TOL, TRUE_PEAK_MAX = -14.0, 1.0, -1.5


def cadence_problems(shot_count, voice_seconds):
    """The workbook's one measurable pacing rule: 40-60 shots per 80 s of voice."""
    if not voice_seconds:
        return ["cut cadence cannot be measured: no voice duration recorded"]
    rate = float(shot_count) * CADENCE_WINDOW / float(voice_seconds)
    if CADENCE_MIN <= rate <= CADENCE_MAX:
        return []
    return ["cut cadence %.1f shots per 80 s (%d shots over %.1f s) is outside the "
            "documented 40-60; ticket 06 owns this" % (rate, shot_count, voice_seconds)]


def sound_problems(integrated_lufs, true_peak_dbtp, planned_sfx=0, cue_count=0):
    """Measured against the target, never the target recited as the result."""
    problems = []
    if integrated_lufs is None:
        problems.append("integrated loudness was never measured")
    elif abs(float(integrated_lufs) - LUFS_TARGET) > LUFS_TOL:
        problems.append("integrated %.1f LUFS is outside the target -14 +/- 1 LUFS"
                        % float(integrated_lufs))
    if true_peak_dbtp is None:
        problems.append("true peak was never measured")
    elif float(true_peak_dbtp) > TRUE_PEAK_MAX:
        problems.append("true peak %.1f dBTP is above the %.1f dBTP ceiling"
                        % (float(true_peak_dbtp), TRUE_PEAK_MAX))
    if planned_sfx and not cue_count:
        problems.append("plan lists %d timed SFX but no licensed SFX cue was mixed"
                        % int(planned_sfx))
    return problems


def measure_loudness(path):
    """ebur128 over the final file. Numbers only: nothing here looks at a frame."""
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path,
                        "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True, timeout=1800)
    text = (p.stderr or "") + (p.stdout or "")
    if p.returncode != 0:
        raise RuntimeError("ebur128 failed: " + text[-300:])
    # ebur128 prints progress samples first (I:-70.0 at start-up) and the integrated
    # result last, under "Summary:". Reading the first I: measured the wrong number.
    summary = text.rsplit("Summary:", 1)[-1] if "Summary:" in text else text
    lufs = re.search(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", summary)
    peak = re.search(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", summary) or \
        re.search(r"True peak:\s*(-?\d+(?:\.\d+)?)", summary)
    return {"integrated_lufs": float(lufs.group(1)) if lufs else None,
            "true_peak_dbtp": float(peak.group(1)) if peak else None,
            "file": os.path.basename(path), "sha256": file_sha256(path),
            "measured_at": layout.now_iso()}


def file_sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


SOUND_RECEIPT = os.path.join("out", "sound.json")
MIX_RECEIPT = os.path.join("out", "mix.json")


def write_mix_receipt(rdir, video, cues_mixed, method="render_video.mix_audio"):
    """Record which effects went into THIS encode: hash, count and how they were placed."""
    receipt = {"video": os.path.basename(video), "sha256": file_sha256(video),
               "cues_mixed": int(cues_mixed), "method": method,
               "at": layout.now_iso()}
    layout.atomic_write_json(os.path.join(rdir, MIX_RECEIPT), receipt)
    return receipt


def mix_receipt_cues(rdir, video):
    """(cues_mixed, problem). A count of current cue-sheet rows is not evidence."""
    rec = layout.read_json(os.path.join(rdir, MIX_RECEIPT), None)
    if not isinstance(rec, dict) or not rec:
        return 0, "no mix receipt (out/mix.json): no evidence an effect was in this encode"
    if rec.get("sha256") != file_sha256(video):
        return 0, "mix receipt is stale: it describes a different encode"
    return int(rec.get("cues_mixed") or 0), ""


def write_sound_receipt(rdir, video, measured, planned_sfx=0, cues=0):
    """Persist what ebur128 said about THIS file: hash first, numbers second."""
    receipt = {"video": os.path.basename(video), "sha256": file_sha256(video),
               "integrated_lufs": measured.get("integrated_lufs"),
               "true_peak_dbtp": measured.get("true_peak_dbtp"),
               "planned_sfx": int(planned_sfx), "cues": int(cues),
               "problems": sound_problems(measured.get("integrated_lufs"),
                                          measured.get("true_peak_dbtp"),
                                          planned_sfx, cues),
               "measured_at": measured.get("measured_at") or layout.now_iso()}
    layout.atomic_write_json(os.path.join(rdir, SOUND_RECEIPT), receipt)
    return receipt


def sound_receipt_problems(rdir, video, planned_sfx=0):
    """A reused film needs a measured receipt for the bytes being reused.

    Without this, a re-encoded or older file inherits the loudness of whatever was
    measured last (§D7). Missing, stale or out-of-tolerance all block sound DONE."""
    path = os.path.join(rdir, SOUND_RECEIPT)
    rec = layout.read_json(path, None)
    if not isinstance(rec, dict) or not rec:
        return ["no measured sound receipt (out/sound.json) for the reused film"]
    if not os.path.isfile(video):
        return ["reused film is missing: " + os.path.basename(video)]
    if rec.get("sha256") != file_sha256(video):
        return ["sound receipt is stale: it was measured on a different file (hash mismatch)"]
    # Recompute: a cached problems:[] must never outvote the recorded numbers.
    cues = rec.get("cues") or 0
    problems = sound_problems(rec.get("integrated_lufs"), rec.get("true_peak_dbtp"),
                              planned_sfx, cues)
    if planned_sfx:
        mixed, why = mix_receipt_cues(rdir, video)
        if why:
            problems.append(why + " (a remix is required, not a count of today's cue files)")
        elif not mixed:
            problems.append("mix receipt records no effect in this encode")
    return problems


def ensure_sound(rdir, video, planned_sfx, measure=None):
    """Measure the FINAL file and record the truth before anything is published.

    Cue evidence comes from the mix receipt written when this film was mixed; it is
    never inferred from the cue sheet after the fact."""
    measured = (measure or measure_loudness)(video)
    mixed, why = mix_receipt_cues(rdir, video)
    write_sound_receipt(rdir, video, measured, planned_sfx, mixed)
    problems = sound_problems(measured.get("integrated_lufs"),
                              measured.get("true_peak_dbtp"), planned_sfx, mixed)
    if planned_sfx and why:
        problems.append(why)
    if problems:
        layout.set_ticket(rdir, "10-sound-design.md", "BLOCKED", problems[:4],
                          note="measured before publication")
    elif layout.ticket_states(rdir).get("10-sound-design.md") != "MISSING":
        layout.mark_stage(rdir, "sound", True,
                          ["measured %.1f LUFS integrated, %.1f dBTP true peak"
                           % (measured["integrated_lufs"], measured["true_peak_dbtp"]),
                           "%d licensed cue(s) in the mix receipt" % mixed,
                           "file sha256 " + measured["sha256"]])
    return {"measured": measured, "cues": mixed, "problems": problems}


def lineage_gate(rdir):
    """Script/TTS/voice/STT lineage and the number the audience will read."""
    import qa_gate
    problems, notes = qa_gate.lineage_problems(rdir)
    script = qa_gate.script_body(rdir)
    words = layout.read_json(os.path.join(rdir, layout.WORDS), None)
    if script and isinstance(words, dict):
        try:
            w = layout.canonical_words(words)["words"]
        except Exception:
            w = None
        if w:
            nums, nnotes = qa_gate.numeric_gate(script, w)
            problems.extend(nums)
            notes.update(nnotes)
            diffs = qa_gate.token_diffs(script, w)
            if diffs:
                notes["script_vs_stt"] = diffs
    return problems, notes


DELIVERY_KEYS = (("page", "page"), ("pack", "pack"), ("fallback", "fallback download"))


def http_status(url, timeout=15):
    """The live answer for one URL. Used to re-verify, never to assume."""
    import urllib.request
    try:
        req = urllib.request.Request(url, method="GET",
                                     headers={"User-Agent": "content-studio-delivery-check"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return int(r.status)
    except Exception as e:
        code = getattr(e, "code", None)
        return int(code) if code else 0


RECEIPT_MAX_AGE_S = 900


def delivery_receipt_problems(record, video_path=None, pack_path=None, run_id=None,
                             waiver_ok=None, fetch=None, now=None):
    """A local page is not a delivery (§D9). The receipt is checked, not trusted."""
    record = record if isinstance(record, dict) else {}
    problems = []
    if run_id and record.get("run_id") and record.get("run_id") != run_id:
        problems.append("receipt belongs to run %r, not %r" % (record.get("run_id"), run_id))
    elif run_id and not record.get("run_id"):
        problems.append("receipt names no run: it could be another run's publication")
    if not str(record.get("url") or "").startswith("https://"):
        problems.append("no https delivery URL recorded")
    for key, label in DELIVERY_KEYS:
        ent = record.get(key)
        if not isinstance(ent, dict) or not str(ent.get("url") or "").startswith("https://"):
            problems.append("no %s URL recorded" % label)
            continue
        if ent.get("http") != 200:
            problems.append("%s returned HTTP %s, not 200" % (label, ent.get("http")))
            continue
        if fetch is not None:
            live = fetch(ent["url"])
            if live != 200:
                problems.append("%s does not answer 200 now (got %s)" % (label, live))
    if fetch is None:
        # No live check supplied: the recorded check has to be recent to count.
        stamp = record.get("verified_at") or record.get("checked_at")
        age = None
        if stamp:
            try:
                from datetime import datetime, timezone
                then = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
                if then.tzinfo is None:
                    then = then.replace(tzinfo=timezone.utc)
                age = (now or datetime.now(timezone.utc)).timestamp() - then.timestamp()
            except Exception:
                age = None
        if age is None:
            problems.append("no fresh remote verification: receipt has no verified_at")
        elif age > RECEIPT_MAX_AGE_S:
            problems.append("remote verification is stale: checked %.0f s ago" % age)
    waiver = str(record.get("waiver") or "").strip()
    if not waiver:
        problems.append("no recorded preview waiver (the 240p copy decision is not written down)")
    elif waiver_ok is False:
        problems.append("recorded waiver is not this run's: no preview-copy decision on file")
    if video_path:
        if not os.path.isfile(video_path):
            problems.append("final film is missing: " + os.path.basename(video_path))
        else:
            actual = file_sha256(video_path)
            if record.get("video_sha256") != actual:
                problems.append("recorded video hash does not match the file (stale receipt)")
    if pack_path:
        if not os.path.isfile(pack_path):
            problems.append("delivery pack is missing")
        else:
            actual = file_sha256(pack_path)
            if record.get("pack_sha256") != actual:
                problems.append("recorded pack hash does not match the file (stale receipt)")
            members = pack_members(pack_path)
            for need, label in ((".mp4", "film"), ("caption", "caption"), ("sources", "sources")):
                if not any(need in n.lower() for n in members):
                    problems.append("pack holds no %s file" % label)
    return problems


def pack_members(path):
    import zipfile
    try:
        with zipfile.ZipFile(path) as z:
            return z.namelist()
    except Exception:
        return []


def write_pack(rdir, out_dir, video, caption_path, source_paths, waiver=""):
    """One pack: the film, the caption, the source list and the recorded waiver."""
    import zipfile
    pack_dir = os.path.join(out_dir, "pack")
    os.makedirs(pack_dir, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", os.path.basename(video).rsplit(".", 1)[0]).strip("-")
    pack_path = os.path.join(pack_dir, slug + "-pack.zip")
    tmp = pack_path + ".partial"
    lines = ["# Sources", ""]
    for p in source_paths or []:
        if not os.path.isfile(p):
            continue
        try:
            doc = json.load(open(p, encoding="utf-8"))
        except Exception:
            doc = None
        rows = doc if isinstance(doc, list) else (doc or {}).get("facts") or []
        for f in rows:
            if isinstance(f, dict) and f.get("url"):
                lines.append("- %s — %s" % (str(f.get("claim") or f.get("value") or "")[:140],
                                            f["url"]))
    if len(lines) == 2:
        lines.append("- No source file was supplied with this run.")
    lines += ["", "## Preview copy", "", waiver or "No preview-copy decision recorded.", ""]
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(video, os.path.basename(video))
        if os.path.isfile(caption_path):
            z.write(caption_path, "caption.md")
        z.writestr("sources.md", "\n".join(lines))
    os.replace(tmp, pack_path)
    return {"ok": True, "path": pack_path, "members": pack_members(pack_path),
            "sha256": file_sha256(pack_path)}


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

    # The camera plan must be one the renderer can execute, not a name it ignores.
    unknown = []
    for r in rows:
        name = str(r.get("motion") or "").strip().lower()
        if name and name not in MOTIONS:
            unknown.append("shot %s motion %r is not implemented" % (r["scene"], name))
        try:
            _anchor(r)
        except ValueError as e:
            unknown.append(str(e))
        if not r.get("motion"):
            notes.setdefault("motion_missing", []).append(r["scene"])
    problems.extend(unknown)

    # Pacing: the one measurable rate rule in the workbook.
    if rows and voice_dur:
        problems.extend(cadence_problems(len(rows), voice_dur))

    # QA / critic / fact-check: approvals belong to a specific spoken body.
    import qa_gate
    problems.extend(qa_gate.review_problems(rdir))

    # Script -> caption lineage and the numbers actually burned.
    lineage_probs, lineage_notes = lineage_gate(rdir)
    problems.extend(lineage_probs)
    notes["lineage"] = lineage_notes

    # Tickets 00-07 are prerequisites of a render, not paperwork after it.
    front = list(layout.TICKETS[:8])
    problems.extend(layout.ticket_problems(rdir, front))

    # Flow provenance: a reference-dependent run needs receipts, not a caveat.
    try:
        import ref_check
        problems.extend(ref_check.run_provenance_problems(rdir))
    except Exception as e:  # a broken receipt check is not a silent pass
        problems.append("provenance check failed: " + str(e)[:160])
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
                    "text": " ".join(x["text"] for x in c),
                    "words": [dict(w) for w in c]})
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


HIGHLIGHT_COLOUR = "&H4AD8FF&"    # #FFD84A, the accepted highlight, BGR order
BASE_COLOUR = "&HFFFFFF&"


def _word_line(words, active):
    """The whole line, with the word being spoken in the accent colour."""
    parts = []
    for i, w in enumerate(words):
        token = ass_text(w["text"])
        if i == active:
            parts.append("{\\1c" + HIGHLIGHT_COLOUR + "}" + token + "{\\1c" + BASE_COLOUR + "}")
        else:
            parts.append(token)
    return " ".join(parts)


def write_ass(path, cues, highlight=True):
    """One event per word, so the spoken word is painted as it is said.

    Timing is the STT word boundary, never an estimate: a word starts when it is spoken
    and holds until the next word starts; the last word holds to the end of its line.
    """
    lines = [ASS_HEADER]
    events = 0
    for c in cues:
        words = c.get("words") or []
        if not highlight or not words:
            lines.append("Dialogue: 0,%s,%s,Cap,,0,0,0,,{\\fad(70,60)}%s" % (
                ass_time(c["start"]), ass_time(c["end"]), ass_text(c["text"])))
            events += 1
            continue
        for i, w in enumerate(words):
            start = float(w.get("start", c["start"]))
            end = float(words[i + 1]["start"]) if i + 1 < len(words) else float(c["end"])
            if end <= start:
                end = start + 0.12
            lines.append("Dialogue: 0,%s,%s,Cap,,0,0,0,,{\\fad(40,30)}%s" % (
                ass_time(start), ass_time(end), _word_line(words, i)))
            events += 1
    layout.atomic_write_text(path, "\n".join(lines) + "\n")
    return events


# ---------------------------------------------------------------------- motion

# The shot list records a camera move and a focal anchor per shot. The renderer used
# to ignore both and assign `idx % 3` (e541 §D8), so the documented plan executed
# nothing. Names map to an explicit move; the anchor is the crop point.
MOTIONS = {
    "strong push in": ("in", 0.16),
    "slow push in": ("in", 0.08),
    "push in": ("in", 0.08),
    "pull back": ("out", 0.10),
    "slow pull back": ("out", 0.06),
    "slow drift": ("drift", 0.07),
    "drift": ("drift", 0.07),
}
DEFAULT_MOTION = "slow drift"      # legacy rows with no motion recorded


def _anchor(row):
    """(x, y) as 0..1 focal fractions, read from what the row actually records.

    The shot list writes prose: 'honey drop at x~52%, y~38%'. First x~/y~ pair wins;
    anything outside 0-100% is a broken record, not a reason to guess."""
    a = row.get("anchor")
    if isinstance(a, (list, tuple)) and len(a) >= 2:
        ax, ay = float(a[0]), float(a[1])
    elif isinstance(a, dict):
        ax, ay = float(a.get("x", 0.5)), float(a.get("y", 0.5))
    else:
        text = str(a or "")
        xs = re.findall(r"x\s*[~≈]?\s*(-?\d{1,3}(?:\.\d+)?)\s*%", text, re.I)
        ys = re.findall(r"y\s*[~≈]?\s*(-?\d{1,3}(?:\.\d+)?)\s*%", text, re.I)
        ax = float(xs[0]) / 100.0 if xs else 0.5
        ay = float(ys[0]) / 100.0 if ys else 0.5
    if not (0.0 <= ax <= 1.0) or not (0.0 <= ay <= 1.0):
        raise ValueError("shot %s anchor x=%.2f y=%.2f is outside 0-1 (recorded %r)"
                         % (row.get("scene") or row.get("shot") or "?", ax, ay,
                            str(a)[:70]))
    return ax, ay


def motion_expr(row, frames):
    """(zoom, x, y) for one shot, from its own recorded motion and anchor."""
    f = max(frames, 1)
    name = str(row.get("motion") or "").strip().lower()
    if name not in MOTIONS:
        if name:
            raise ValueError("shot %s motion %r is not implemented (known: %s)"
                             % (row.get("scene") or row.get("shot") or "?", name,
                                ", ".join(sorted(MOTIONS))))
        name = DEFAULT_MOTION
    kind, amount = MOTIONS[name]
    ax, ay = _anchor(row)
    if kind == "in":
        z = "1+%.3f*on/%d" % (amount, f)
    elif kind == "out":
        z = "%.3f-%.3f*on/%d" % (1.0 + amount, amount, f)
    else:
        z = "%.3f" % (1.0 + amount)
    if kind == "drift":
        # a sideways move from the anchor, eased across the hold
        x = "(iw-iw/zoom)*(%.3f+0.20*on/%d)" % (ax, f)
    else:
        x = "(iw-iw/zoom)*%.3f" % ax
    y = "(ih-ih/zoom)*%.3f" % ay
    return (z, x, y)


def render_scenes(rows, work, fps=FPS):
    parts = []
    for i, r in enumerate(rows):
        dur = max(0.30, r["end"] - r["start"])
        frames = max(2, int(round(dur * fps)))
        z, x, y = motion_expr(r, frames)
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
    """Mix from the authored cue sheet when one exists.

    The cue sheet is the only thing that says WHEN an effect happens; falling back to
    'six files at six shot starts' let an unscheduled file pass as a cue (§D7)."""
    voice = os.path.join(rdir, layout.VOICE)
    music = licensed_files(rdir, "music")
    cue_rows = [r for r in sfx_cue_rows(rdir, voice_dur) if r.get("ok")]
    sfx = [r["path"] for r in cue_rows]   # no cue sheet row, no effect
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
    for k, f in enumerate(sfx):
        start = cue_rows[k]["start"]
        cmd += ["-i", f]
        filters.append("[%d:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                       "volume=0.35,adelay=%d|%d[sfx%d]" % (idx, int(start * 1000),
                                                             int(start * 1000), k))
        mix_labels.append("[sfx%d]" % k)
        idx += 1
    # loudnorm aims at -1.5 dBTP but overshoots it (measured -1.1 dBTP on this film's
    # first master), so a true-peak limiter sits after it: the ceiling is enforced, not
    # aimed at (2026-12-31).
    filters.append("%samix=inputs=%d:duration=first:dropout_transition=2,"
                   "loudnorm=I=-14:TP=-2.5:LRA=11,alimiter=limit=0.66:level=false[aout]"
                   % ("".join(mix_labels), len(mix_labels)))
    mixed = os.path.join(work, "mix.wav")
    cmd += ["-filter_complex", ";".join(filters), "-map", "[aout]",
            "-t", "%.3f" % voice_dur, "-ar", "48000", "-ac", "2", mixed]
    run(cmd, timeout=1200)
    return mixed, {"music": len(music), "sfx": len(sfx),
                   "sfx_cues": len(cue_rows), "voice": 1,
                   "sfx_rejected": [r["why"] for r in sfx_cue_rows(rdir, voice_dur)
                                    if not r.get("ok")][:6]}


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


def write_page(out_dir, mp4_name, caption, title, pack_name="", fallback_name="",
               sources="", waiver=""):
    """One page: the film, the pack, the fallback download, the sources and the waiver.

    A link is written only when its file is on disk, and prepare_delivery() builds the
    pack BEFORE this runs, so a fresh run cannot end up with a pack and no button."""
    cap_js = json.dumps(caption, ensure_ascii=False)
    rows = ['<div class="row"><a class="btn" href="%s" download>Download MP4</a>'
            '<button class="btn" id="copy">Copy caption</button></div>' % mp4_name]
    if pack_name:
        rows.append('<div class="row"><a class="btn" href="pack/%s" download>Download pack '
                    '(film, caption, sources)</a></div>' % pack_name)
    if fallback_name:
        rows.append('<div class="row"><a class="btn" href="%s" download>Fallback download '
                    '(H.264)</a></div>' % fallback_name)
    rows_html = "\n".join(rows)
    sources_html = ("<details><summary>Sources</summary><pre>%s</pre></details>"
                    % _escape(sources)) if sources else ""
    waiver_html = ('<p class="muted">%s</p>' % _escape(waiver)) if waiver else ""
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
%s
<pre id="cap">%s</pre>
%s
%s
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
""" % (title, title, mp4_name, rows_html, _escape(caption), sources_html, waiver_html, cap_js)
    layout.atomic_write_text(os.path.join(out_dir, "index.html"), html)


def _escape(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


# ------------------------------------------------------------------- delivery
# One delivery path (§D9): a film, a pack, a page that links both plus a fallback,
# and a receipt the publisher writes. Nothing here invents permission: the preview
# waiver is read from THIS run, and a receipt is bound to this run's bytes.

def run_waiver(rdir):
    """The preview-copy decision for this run, from this run's own records."""
    brief = layout.read_json(os.path.join(rdir, "brief.json"), {}) or {}
    waiver = str(brief.get("preview_waiver") or "").strip()
    if waiver:
        return waiver
    p = os.path.join(rdir, "tickets", "11-qa-delivery.md")
    if os.path.isfile(p):
        for line in open(p, encoding="utf-8").read().splitlines():
            if re.search(r"(?i)240p", line) and re.search(r"(?i)waiv", line):
                return line.strip("- ").strip()
    return ""


SFX_CUES = os.path.join("audio", "sfx", "cues.json")
LICENCE_NAME = re.compile(r"(?i)^(licence|license)")


def _sfx_licence(rdir, path, row):
    """A cue is licensed when its licence record RESOLVES: a URL or a real file.

    A nonempty string used to count; '/missing/licence.txt' is not a licence (§D7)."""
    named = str(row.get("licence") or row.get("license") or "").strip()
    if named:
        if re.match(r"^https://\S+\.\S+", named):
            return named
        cands = [named] if os.path.isabs(named) else [
            os.path.join(rdir, named), os.path.join(rdir, "audio", "sfx", named),
            os.path.join(os.path.dirname(path), named)]
        for cand in cands:
            if os.path.isfile(cand):
                return cand
        return ""
    d = os.path.dirname(path)
    if os.path.isdir(d):
        for name in os.listdir(d):
            if LICENCE_NAME.match(name):
                return os.path.join(d, name)
    return ""


def sfx_cue_rows(rdir, voice_seconds=None):
    """The authored cue sheet: file, time inside the film, and a licence that exists.

    Counting audio files as cues is what let an unlicensed, unscheduled .wav pass as
    '1 licensed timed cue'; a cue past the end of the film is not a cue either (§D7)."""
    doc = layout.read_json(os.path.join(rdir, SFX_CUES), None)
    if not doc:
        return []
    if voice_seconds is None:
        try:
            voice_seconds = duration_of(os.path.join(rdir, layout.VOICE))
        except Exception:
            voice_seconds = None
    rows_in = doc if isinstance(doc, list) else doc.get("cues") or []
    rows = []
    for r in rows_in:
        if not isinstance(r, dict):
            continue
        name = str(r.get("file") or "")
        path = name if os.path.isabs(name) else os.path.join(rdir, "audio", "sfx", name)
        try:
            start = float(r.get("start"))
        except (TypeError, ValueError):
            start = None
        licence = _sfx_licence(rdir, path, r)
        in_film = start is not None and start >= 0 and (
            voice_seconds is None or start < float(voice_seconds))
        ok = bool(name and os.path.isfile(path) and licence and in_film)
        rows.append({**r, "path": path, "start": start, "licence": licence,
                     "ok": ok, "why": "" if ok else (
                         "no file" if not (name and os.path.isfile(path)) else
                         "no resolvable licence" if not licence else
                         "cue start outside the film")})
    return rows


def planned_sfx_count(rdir):
    """Does the plan promise sound effects at all? Any SFX mention counts."""
    p = os.path.join(rdir, layout.PLAN)
    if not os.path.isfile(p):
        return 0
    text = open(p, encoding="utf-8").read()
    return 1 if re.search(r"(?i)\bsfx\b|sound effect|cue list", text) else 0


def prepare_delivery(rdir, out_dir, video, caption, fallback=None):
    """Pack first, then page. A page that cannot link the pack is not a delivery page."""
    sources = [os.path.join(rdir, n) for n in ("02_facts.json",)
               if os.path.isfile(os.path.join(rdir, n))]
    waiver = run_waiver(rdir)
    pack = write_pack(rdir, out_dir, video, os.path.join(rdir, layout.CAPTION),
                      sources, waiver=waiver)
    fallback_name = ""
    if fallback and os.path.isfile(fallback):
        fallback_name = "fallback-" + os.path.basename(fallback)
        shutil.copy2(fallback, os.path.join(out_dir, fallback_name))
    elif os.path.isdir(out_dir):
        # Reuse rewrites the page too: keep the fallback the first preparation left.
        existing = sorted(n for n in os.listdir(out_dir) if n.startswith("fallback-"))
        if existing:
            fallback_name = existing[0]
    sources_text = ""
    for p in sources:
        try:
            doc = json.load(open(p, encoding="utf-8"))
        except Exception:
            continue
        rows = doc if isinstance(doc, list) else (doc or {}).get("facts") or []
        sources_text += "".join("- %s — %s\n" % (str(f.get("claim") or f.get("value") or "")[:140],
                                                 f.get("url"))
                                for f in rows if isinstance(f, dict) and f.get("url"))
    slug = re.sub(r"[^a-z0-9]+", "-", os.path.basename(video).rsplit(".", 1)[0]).strip("-")
    write_page(out_dir, os.path.basename(video), caption, slug,
               pack_name=os.path.basename(pack["path"]),
               fallback_name=fallback_name, sources=sources_text, waiver=waiver)
    return {"pack": pack, "fallback": fallback_name, "waiver": waiver}


def delivery_outcome(rdir, out_dir, video, caption, args, checks=None, sound=None,
                     planned_sfx=None, fallback=None):
    """Prepare the pack and page, measure the sound, and decide what is true.

    A remote receipt is never refreshed to match new bytes: if the local film or pack
    changed, the old remote verification is dropped and must be repeated (§D9)."""
    receipt_path = os.path.join(out_dir, "delivery.json")
    prepared = prepare_delivery(rdir, out_dir, video, caption, fallback=fallback)
    pack = prepared["pack"]
    record = layout.read_json(receipt_path, {}) or {}
    video_sha = file_sha256(video)
    pack_sha = pack["sha256"]
    changed_parts = []
    if record.get("video_sha256") and record["video_sha256"] != video_sha:
        changed_parts.append("film")
    if record.get("pack_sha256") and record["pack_sha256"] != pack_sha:
        changed_parts.append("pack")
    if changed_parts:
        for key in ("url", "page", "pack", "fallback"):
            record.pop(key, None)
        record["invalidated"] = ("remote verification invalidated: the local %s changed "
                                 "after it was published" % " and ".join(changed_parts))
    record.update({"run_id": os.path.basename(os.path.realpath(rdir)),
                   "video": os.path.basename(video),
                   "video_sha256": video_sha,
                   "pack_path": pack["path"],
                   "pack_sha256": pack_sha,
                   "fallback_file": prepared["fallback"],
                   "waiver": prepared["waiver"],
                   "prepared_at": layout.now_iso()})
    layout.atomic_write_json(receipt_path, record)

    sound_report = None
    if sound:
        measured, planned, cues = sound
        sound_probs = sound_problems(measured.get("integrated_lufs"),
                                     measured.get("true_peak_dbtp"), planned, cues)
        write_sound_receipt(rdir, video, measured, planned, cues)
        sound_report = {"measured": measured, "planned_sfx": planned, "cues": cues,
                        "problems": sound_probs}
        if sound_probs:
            layout.mark_stage(rdir, "sound", False, sound_probs,
                              note="measured on the final file")
        elif layout.ticket_states(rdir).get("10-sound-design.md") != "MISSING":
            layout.mark_stage(rdir, "sound", True,
                              ["measured %.1f LUFS integrated, %.1f dBTP true peak"
                               % (measured["integrated_lufs"], measured["true_peak_dbtp"]),
                               "file sha256 " + measured["sha256"]])
    elif planned_sfx is not None:
        # Reuse: trust only a receipt measured on these exact bytes, or measure now.
        sound_probs = sound_receipt_problems(rdir, video, planned_sfx)
        if sound_probs:
            measured = measure_loudness(video)
            mixed, _why = mix_receipt_cues(rdir, video)
            write_sound_receipt(rdir, video, measured, planned_sfx, mixed)
            sound_probs = sound_receipt_problems(rdir, video, planned_sfx)
        sound_report = {"reused": True, "problems": sound_probs}
        if sound_probs:
            layout.set_ticket(rdir, "10-sound-design.md", "BLOCKED", sound_probs,
                              note="reused film, no matching sound receipt")
        else:
            rec = layout.read_json(os.path.join(rdir, SOUND_RECEIPT), {}) or {}
            layout.mark_stage(rdir, "sound", True,
                              ["measured %.1f LUFS integrated, %.1f dBTP true peak"
                               % (rec.get("integrated_lufs") or 0,
                                  rec.get("true_peak_dbtp") or 0),
                               "file sha256 " + str(rec.get("sha256"))])

    # Every local asset is bound to the record; the remote half is decided by the
    # publisher's receipt. This is a delivery path, so it carries the same gates as
    # recording one: board 00-10 + 12, the run's own waiver, and the sound receipt.
    local_problems = delivery_receipt_problems(
        dict(record, url=record.get("url") or "", page=record.get("page") or {},
             pack=record.get("pack") or {}, fallback=record.get("fallback") or {}),
        video_path=video, pack_path=pack["path"], run_id=record["run_id"],
        waiver_ok=bool(prepared["waiver"]))
    local_problems.extend(layout.pre_publish_problems(rdir))
    if not prepared["waiver"]:
        local_problems.append("no preview-copy waiver recorded for this run: "
                              "the decision belongs to this run, not another one")
    if sound_report and sound_report.get("problems"):
        local_problems.extend(sound_report["problems"])
    if local_problems:
        layout.set_ticket(rdir, "11-qa-delivery.md", "BLOCKED",
                          ["local page prepared, not a delivery: " + os.path.basename(video)]
                          + local_problems[:4], note="delivery receipt incomplete")
        layout.set_stage(rdir, "delivery", "blocked", local_problems[:4])
        return {"delivered": False, "problems": local_problems, "pack": pack,
                "sound": sound_report}
    res = layout.mark_stage(rdir, "delivery", True,
                            [record["url"], "page+pack+fallback HTTP 200",
                             "video sha256 " + record["video_sha256"]])
    after = layout.post_publish_problems(rdir) if res.get("ok") else []
    return {"delivered": bool(res.get("ok")) and not after, "problems": after,
            "pack": pack, "sound": sound_report, "ticket": res}


def record_delivery(rdir, receipt_path):
    """Close ticket 11 on a publisher's receipt, after re-checking everything.

    Absent local assets are a failure, not a skipped check. Tickets 00-10 and 12 must
    already be done, the sound receipt must match these bytes, the receipt must name
    this run, and the remote assets must answer 200 now (or carry a fresh check)."""
    out_dir = os.path.join(rdir, "out")
    run_id = os.path.basename(os.path.realpath(rdir))
    record = layout.read_json(receipt_path, None)
    if not isinstance(record, dict):
        res = layout.set_ticket(rdir, "11-qa-delivery.md", "BLOCKED",
                                ["delivery receipt unreadable: " + str(receipt_path)],
                                note="no receipt")
        return {"ok": False, "errors": ["delivery receipt unreadable: " + str(receipt_path)],
                "ticket": res}
    problems = []
    video = record.get("video_path") or ""
    if not video and os.path.isdir(out_dir):
        cand = sorted(n for n in os.listdir(out_dir) if n.endswith("-hevc.mp4"))
        video = os.path.join(out_dir, cand[0]) if cand else ""
    if not video or not os.path.isfile(video):
        problems.append("no local film to deliver: %s" % (video or "out/*-hevc.mp4"))
    pack_path = record.get("pack_path") or ""
    if not pack_path and os.path.isdir(os.path.join(out_dir, "pack")):
        packs = sorted(n for n in os.listdir(os.path.join(out_dir, "pack"))
                       if n.endswith("-pack.zip"))
        pack_path = os.path.join(out_dir, "pack", packs[0]) if packs else ""
    if not pack_path or not os.path.isfile(pack_path):
        problems.append("no local delivery pack to publish")
    problems.extend(layout.pre_publish_problems(rdir))
    if video and os.path.isfile(video):
        problems.extend(sound_receipt_problems(rdir, video, planned_sfx_count(rdir)))
    waiver = run_waiver(rdir)
    problems.extend(delivery_receipt_problems(
        record, video_path=video or None, pack_path=pack_path or None, run_id=run_id,
        waiver_ok=bool(waiver) and str(record.get("waiver") or "").strip() == waiver))
    layout.atomic_write_json(os.path.join(out_dir, "delivery.json"), record)
    if problems:
        res = layout.set_ticket(rdir, "11-qa-delivery.md", "BLOCKED",
                                problems[:6], note="delivery receipt rejected")
        layout.set_stage(rdir, "delivery", "blocked", problems[:6])
        return {"ok": False, "stage": "delivery", "ticket": res, "errors": problems}
    res = layout.mark_stage(rdir, "delivery", True,
                            [record.get("url", ""), "page+pack+fallback HTTP 200",
                             "video sha256 " + str(record.get("video_sha256"))])
    # After publication the board records the final confirmation; if it has not, the
    # run is not handed over as finished.
    after = layout.post_publish_problems(rdir) if res.get("ok") else []
    if after:
        layout.set_ticket(rdir, "12-critic-review.md", "BLOCKED", after[:4],
                          note="final delivery confirmation outstanding")
    return {"ok": bool(res.get("ok")) and not after, "stage": "delivery",
            "url": record.get("url"), "ticket": res,
            "errors": (res.get("problems") or []) + after}


HERE_NOW = os.path.expanduser("~/your-setup/scripts/deploy/here-now.mjs")


def parse_herenow_output(text):
    """The installed publisher prints the site URL, then optional claim/expiry lines."""
    lines = [ln.strip() for ln in str(text or "").splitlines() if ln.strip()]
    url = next((ln for ln in lines if ln.startswith("https://")), "")
    expires = next((ln.split(":", 1)[1].strip() for ln in lines
                    if ln.lower().startswith("expires:")), "")
    claim = next((ln.split(":", 1)[1].strip() for ln in lines
                  if ln.lower().startswith("claim:")), "")
    return {"url": url.rstrip("/"), "expires_at": expires, "claim_url": claim}


def delivery_assets(out_dir):
    """(page, pack, fallback) as relative paths actually present in out/."""
    page = "index.html" if os.path.isfile(os.path.join(out_dir, "index.html")) else ""
    pack_dir = os.path.join(out_dir, "pack")
    packs = sorted(n for n in os.listdir(pack_dir) if n.endswith("-pack.zip")) \
        if os.path.isdir(pack_dir) else []
    pack = "pack/" + packs[0] if packs else ""
    fallbacks = sorted(n for n in os.listdir(out_dir) if n.startswith("fallback-")) \
        if os.path.isdir(out_dir) else []
    fallback = fallbacks[0] if fallbacks else ""
    return {"page": page, "pack": pack, "fallback": fallback}


def publish(rdir, out_dir, video, publisher=None, status_fn=None, planned_sfx=None,
            measure=None):
    """Publish the prepared page and pack with here-now, after every gate passes.

    Two ordering rules: the final film's sound is measured, judged and its ticket
    completed BEFORE the board is read — so a fresh run can establish its sound evidence
    in this same call — and the receipt is built from the publisher's real output plus
    live HTTP checks of the three assets. A publication that fails after upload is
    reported as a failure with the URL it did create, never as delivered."""
    planned_sfx = planned_sfx_count(rdir) if planned_sfx is None else planned_sfx
    # Sound first: this call may complete ticket 10, so the board must be read after
    # that, never before — a stale OPEN status must not force a second invocation.
    sound = ensure_sound(rdir, video, planned_sfx, measure=measure)
    problems = layout.pre_publish_problems(rdir)
    waiver = run_waiver(rdir)
    if not waiver:
        problems.append("no preview-copy waiver recorded for this run")
    problems.extend(sound["problems"])
    if problems:
        layout.set_ticket(rdir, "11-qa-delivery.md", "BLOCKED", problems[:5],
                          note="publication refused by prerequisites")
        layout.set_stage(rdir, "delivery", "blocked", problems[:5])
        return {"ok": False, "stage": "delivery", "errors": problems}
    assets = delivery_assets(out_dir)
    for key in ("page", "pack", "fallback"):
        if not assets[key]:
            problems.append("no %s file prepared in out/ to publish" % key)
    if problems:
        return {"ok": False, "stage": "delivery", "errors": problems}

    if publisher is None:
        if not os.path.isfile(HERE_NOW):
            return {"ok": False, "errors": ["here-now publisher missing: " + HERE_NOW]}
        # The installed tool takes the directory as its first argument and prints the
        # live URL on stdout (then optional claim/expiry lines). No subcommand.
        p = subprocess.run(["node", HERE_NOW, out_dir],
                           capture_output=True, text=True, timeout=900)
        if p.returncode != 0:
            return {"ok": False, "errors": ["here-now failed: "
                                            + (p.stderr or p.stdout or "")[-300:]]}
        out = parse_herenow_output(p.stdout)
    else:
        out = publisher(out_dir)
        if not isinstance(out, dict):
            out = {"url": str(out or "")}
        out = {"url": str(out.get("url") or "").rstrip("/"),
               "expires_at": out.get("expires_at", ""),
               "claim_url": out.get("claim_url", "")}
    if not out["url"].startswith("https://"):
        return {"ok": False, "errors": ["publisher returned no https URL"],
                "publisher_output": out}

    base = out["url"]
    urls = {"page": base + "/" + assets["page"] if assets["page"] else "",
            "pack": base + "/" + assets["pack"] if assets["pack"] else "",
            "fallback": base + "/" + assets["fallback"] if assets["fallback"] else ""}
    status_fn = status_fn or http_status
    http = {k: (status_fn(u) if u else 0) for k, u in urls.items()}
    record = {"run_id": os.path.basename(os.path.realpath(rdir)), "url": base,
              "expires_at": out.get("expires_at", ""),
              "page": {"url": urls["page"], "http": http["page"]},
              "pack": {"url": urls["pack"], "http": http["pack"]},
              "fallback": {"url": urls["fallback"], "http": http["fallback"]},
              "video_path": video, "video_sha256": file_sha256(video),
              "pack_path": os.path.join(out_dir, assets["pack"]),
              "pack_sha256": file_sha256(os.path.join(out_dir, assets["pack"])),
              "waiver": waiver, "verified_at": layout.now_iso()}
    layout.atomic_write_json(os.path.join(out_dir, "delivery.json"), record)
    bad = [k for k, code in http.items() if code != 200]
    if bad:
        layout.set_ticket(rdir, "11-qa-delivery.md", "BLOCKED",
                          ["published at %s but %s did not answer 200"
                           % (base, ", ".join(bad))], note="live verification failed")
        layout.set_stage(rdir, "delivery", "blocked", bad)
        return {"ok": False, "stage": "delivery", "url": base,
                "errors": ["%s did not answer 200" % b for b in bad], "receipt": record}
    res = record_delivery(rdir, os.path.join(out_dir, "delivery.json"))
    res.setdefault("url", base)
    return res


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
    ap.add_argument("--publish", action="store_true",
                    help="prepare, publish through here-now and record the verified receipt")
    ap.add_argument("--record-delivery", default="",
                    help="JSON receipt from the publisher (page/pack/fallback URLs, HTTP codes, "
                         "hashes); closes ticket 11 only when every check passes")
    a = ap.parse_args(argv)

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        return j({"ok": False, "error": "ffmpeg/ffprobe missing"}, 4)

    rdir = os.path.join(ROOT, "runs", a.run_id)
    if not os.path.isdir(rdir):
        return j({"ok": False, "error": "run not found: " + a.run_id}, 2)

    layout.repair_stage(rdir)
    norm = layout.normalize(rdir)
    if norm.get("conflicts"):
        return j({"ok": False, "stage": "normalize", "error": "conflicting legacy copies",
                  "conflicts": norm["conflicts"]}, 2)

    ok, problems, notes, rows = validate(rdir)
    if not ok:
        return j({"ok": False, "stage": "validate", "run_id": a.run_id,
                  "errors": problems, "notes": notes}, 2)
    if a.record_delivery:
        res = record_delivery(rdir, a.record_delivery)
        return j(res, 0 if res.get("ok") else 2)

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
            if a.publish:
                prepare_delivery(rdir, out_dir, hevc_path, caption)
                res = publish(rdir, out_dir, hevc_path)
                return j(res, 0 if res.get("ok") else 2)
            delivery = delivery_outcome(rdir, out_dir, hevc_path, caption, a,
                                        planned_sfx=planned_sfx_count(rdir))
            return j({"ok": True, "stage": "reused", "video": hevc_path,
                      "page": os.path.join(out_dir, "index.html"), "output": checks,
                      "delivered": delivery["delivered"],
                      "delivery_receipt": delivery["problems"]})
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
        # Measured, not typed: the render receipt carries the numbers it can prove.
        words_n = notes.get("words") or 0
        rate = round(words_n / (voice_dur / 60.0), 1) if voice_dur else 0
        report["measured"] = {"voice_seconds": round(voice_dur, 2), "words": words_n,
                              "words_per_minute": rate, "shots": n_parts,
                              "cuts_per_80s": round(n_parts * 80.0 / voice_dur, 1) if voice_dur else 0}
        layout.mark_stage(rdir, "render", True,
                          ["%d scene clips" % n_parts,
                           "voice %.2f s, %d words, %.1f wpm (measured)" % (voice_dur, words_n, rate),
                           "images validated through visual_check.py"])

        audio, mix_info = mix_audio(rdir, silent, work, voice_dur, rows)
        report["audio"] = mix_info
        planned_sfx = planned_sfx_count(rdir)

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
        write_mix_receipt(rdir, hevc_path, mix_info.get("sfx", 0))

        caption = open(os.path.join(rdir, layout.CAPTION), encoding="utf-8").read().strip()
        if a.publish:
            prepare_delivery(rdir, out_dir, hevc_path, caption, fallback=master)
            res = publish(rdir, out_dir, hevc_path)
            return j(res, 0 if res.get("ok") else 2)
        cue_count = mix_info.get("sfx", 0)
        delivery = delivery_outcome(rdir, out_dir, hevc_path, caption, a,
                                    checks=checks,
                                    fallback=master,
                                    sound=(measure_loudness(hevc_path), planned_sfx,
                                           cue_count))
        report.update({"ok": True, "video": hevc_path,
                       "page": os.path.join(out_dir, "index.html"),
                       "delivered": delivery["delivered"],
                       "delivery_receipt": delivery["problems"],
                       "size_mb": checks.get("size_mb"),
                       "sound": delivery.get("sound")})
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
