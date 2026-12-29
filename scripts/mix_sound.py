#!/usr/bin/env python3
"""mix_sound.py - mix voice, music bed and timed SFX into one mastered track.

Usage:
  mix_sound.py <run_id> [--voice path] [--video path] [--out name]

Reads the run's shots/audio (voice track, licensed music bed, licensed SFX with a
licence record each, and the cue list written by sound_design.py), mixes them,
masters to -14 LUFS / -1.5 dBTP, writes:
  shorts/audio/mix/soundtrack.wav   the mastered mix
  shorts/audio/mix/mix_report.json  what went in and what came out (measured)
  shorts/out/<name>-voiced.mp4      the film with the new audio, video stream copied

Every sound is a downloaded licensed recording with a licence record beside it.
Nothing is synthesised. Exit 0 mixed, 1 error, 2 usage.
"""
import argparse, json, os, shutil, subprocess, sys

ROOT = "/data/home/content-studio"
RUNS = os.path.join(ROOT, "runs")
TARGET_LUFS = -14.0
TARGET_TP = -2.8  # AAC re-encoding overshoots the true peak by ~1.2 dB, so the master
            # is mastered lower than the target to land inside it after encoding


def run(cmd, timeout=1800):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise SystemExit("FAILED: " + " ".join(cmd[:6]) + "\n" + (p.stderr or "")[-800:])
    return p


def measure(path):
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af",
                        "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True)
    txt = p.stderr
    lufs = tp = None
    for line in txt.splitlines():
        line = line.strip()
        if line.startswith("I:"):
            try:
                lufs = float(line.split()[1])
            except Exception:
                pass
        if line.startswith("Peak:"):
            try:
                tp = float(line.split()[1])
            except Exception:
                pass
    # the final Summary block holds the integrated value; take the last occurrence
    if "Summary:" in txt:
        tail = txt[txt.rindex("Summary:"):]
        for line in tail.splitlines():
            line = line.strip()
            if line.startswith("I:"):
                try:
                    lufs = float(line.split()[1])
                except Exception:
                    pass
            if line.startswith("Peak:"):
                try:
                    tp = float(line.split()[1])
                except Exception:
                    pass
    return lufs, tp


def _levels(path, start=None, dur=None):
    """(mean dBFS, max dBFS) over a slice, or the whole file. ffmpeg does the measuring."""
    cmd = ["ffmpeg", "-hide_banner", "-nostats"]
    if start is not None:
        cmd += ["-ss", "%.3f" % max(0.0, start)]
    if dur is not None:
        cmd += ["-t", "%.3f" % max(0.1, dur)]
    cmd += ["-i", path, "-af", "volumedetect", "-f", "null", "-"]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    mean = mx = None
    for line in p.stderr.splitlines():
        if "mean_volume:" in line:
            mean = float(line.split("mean_volume:")[1].split("dB")[0])
        elif "max_volume:" in line:
            mx = float(line.split("max_volume:")[1].split("dB")[0])
    return mean, mx


def cue_targets(voice, cues, sfx_dir, window=0.8, lift_db=5.0, cap_db=-6.0,
                unvoiced_db=-50.0, unvoiced_target=-20.0):
    """Per-cue gain so an effect peaks `lift_db` above the voice UNDER it.

    The window is centred on the cue (the effect plays over the voice, not after it)
    and clamped to the file. A window with no voice gets a fixed level instead of a
    reference it cannot see, and says so.
    """
    out = []
    for c in cues:
        start = float(c["start"])
        w_start = max(0.0, start - window / 2.0)
        voiced_mean, _ = _levels(voice, w_start, window)
        sfx_path = os.path.join(sfx_dir, "sfx", c["file"])
        _, sfx_max = _levels(sfx_path)
        if voiced_mean is None or sfx_max is None:
            out.append({"gain": 0.22, "reference": "unmeasured", "target_db": None})
            continue
        if voiced_mean <= unvoiced_db:
            target, reference = unvoiced_target, "unvoiced"
        else:
            target, reference = min(voiced_mean + lift_db, cap_db), "voice"
        gain = 10 ** ((target - sfx_max) / 20.0)
        out.append({"gain": max(0.02, min(8.0, gain)), "reference": reference,
                    "target_db": round(target, 2), "voice_mean_db": round(voiced_mean, 2),
                    "sfx_max_db": round(sfx_max, 2),
                    "capped": bool(reference == "voice" and voiced_mean + lift_db > cap_db)})
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_id")
    ap.add_argument("--voice", default="")
    ap.add_argument("--video", default="")
    ap.add_argument("--out", default="soundtrack")
    ap.add_argument("--sfx-gain-db", type=float, default=0.0,
                    help="lift every effect by this many dB before the master; "
                         "0 keeps the original balance, +16 makes the cues audible "
                         "under voice and bed")
    ap.add_argument("--music-gain-db", type=float, default=0.0,
                    help="lift or drop the music bed by this many dB")
    ap.add_argument("--cue-relative", type=float, default=0.0,
                    help="1 sets each effect's peak relative to the voice under it "
                         "(voice +5 dB, capped at -6 dBFS) instead of a fixed gain")
    ap.add_argument("--glue", type=float, default=0.0,
                    help="1 applies a gentle glue compressor to the whole mix before the "
                         "master, so many cues do not cost loudness by raising the peaks")
    ap.add_argument("--voice-compress", type=float, default=0.0,
                    help="0 keeps the voice untouched; 1 applies a gentle compressor "
                         "(threshold -20 dB, ratio 3) so peaks stop stealing the "
                         "headroom that the effects need")
    ap.add_argument("--voice-gain-db", type=float, default=0.0,
                    help="trim the voice before the master; lowering it makes room for "
                         "effects without driving every cue into the limiter")
    a = ap.parse_args()
    rdir = os.path.join(RUNS, a.run_id)
    if not os.path.isdir(rdir):
        print("run not found:", rdir)
        return 2
    aud = os.path.join(rdir, "shorts", "audio")
    mix_dir = os.path.join(aud, "mix")
    os.makedirs(mix_dir, exist_ok=True)
    out_dir = os.path.join(rdir, "shorts", "out")
    os.makedirs(out_dir, exist_ok=True)

    voice = a.voice or os.path.join(rdir, "audio", "vo-final.mp3")
    if not os.path.isfile(voice):
        print("no voice track:", voice)
        return 1
    cue_path = os.path.join(mix_dir, "cues.json")
    if not os.path.isfile(cue_path):
        print("no cue list:", cue_path, "- run sound_design.py first")
        return 1
    cues = json.load(open(cue_path))["cues"]

    dur = float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", voice]
    ).decode().strip())

    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", voice]
    inputs = [voice]
    voice_chain = ("aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                   "volume=%.4f" % (10 ** (a.voice_gain_db / 20.0)))
    if a.voice_compress:
        voice_chain += (",acompressor=threshold=0.1:ratio=3:attack=8:release=180:"
                        "makeup=1:knee=2.5")
    filters = ["[0:a]" + voice_chain + "[voice]"]
    labels = ["[voice]"]
    idx = 1

    bed = os.path.join(aud, "music", "bed.mp3")
    if os.path.isfile(bed):
        cmd += ["-stream_loop", "-1", "-i", bed]
        inputs.append(bed)
        filters.append("[%d:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                       "volume=%.4f,afade=t=in:st=0:d=1.0,afade=t=out:st=%.2f:d=1.2[music]"
                       % (idx, 0.16 * (10 ** (a.music_gain_db / 20.0)), max(0.5, dur - 1.2)))
        labels.append("[music]")
        idx += 1

    targets = []
    if a.cue_relative:
        targets = cue_targets(voice, cues, aud)
    used_cues = []
    for ci, c in enumerate(cues):
        f = os.path.join(aud, "sfx", c["file"])
        if not os.path.isfile(f):
            continue
        if not os.path.isfile(os.path.join(aud, "sfx", c["file"].replace(".wav", ".licence.json"))):
            continue  # no licence record: this sound does not ship
        cmd += ["-i", f]
        at = int(c["start"] * 1000)
        if targets:
            vol = targets[ci]["gain"] * (10 ** (a.sfx_gain_db / 20.0))
        else:
            vol = (0.30 if c["role"] in ("impact", "paper") else 0.22) * (10 ** (a.sfx_gain_db / 20.0))
        filters.append("[%d:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                       "volume=%.3f,atrim=0:1.2,adelay=%d|%d[sfx%d]"
                       % (idx, vol, at, at, len(used_cues)))
        labels.append("[sfx%d]" % len(used_cues))
        used_cues.append(c)
        idx += 1

    glue = ""
    if a.glue:
        glue = ("acompressor=threshold=0.10:ratio=3:attack=5:release=160:knee=3:"
                "makeup=1,volume=1.0,")
    mix_filter = ("".join(labels) + "amix=inputs=" + str(len(labels)) +
                  ":duration=first:dropout_transition=2:normalize=0,"
                  + glue + "loudnorm=I=" + str(TARGET_LUFS) + ":TP=" + str(TARGET_TP) + ":LRA=11[aout]")
    filters.append(mix_filter)
    mix_wav = os.path.join(mix_dir, "soundtrack.wav")
    cmd += ["-filter_complex", ";".join(filters), "-map", "[aout]", "-t", "%.3f" % dur,
            "-ar", "48000", "-ac", "2", mix_wav]
    run(cmd)

    # Two-pass loudnorm: pass one measures the mix, pass two applies the measured
    # values so the integrated level AND the true peak both land on target. A single
    # pass only lands near, and a manual gain boost pushes the peak over the ceiling.
    raw = mix_wav + ".raw.wav"
    os.replace(mix_wav, raw)
    probe = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", raw, "-af",
         "loudnorm=I=" + str(TARGET_LUFS) + ":TP=" + str(TARGET_TP) + ":LRA=11:print_format=json",
         "-f", "null", "-"], capture_output=True, text=True)
    vals = {}
    try:
        blob = probe.stderr[probe.stderr.rindex("{"): probe.stderr.rindex("}") + 1]
        vals = json.loads(blob)
    except Exception:
        vals = {}
    ln = ("loudnorm=I=" + str(TARGET_LUFS) + ":TP=" + str(TARGET_TP) + ":LRA=11"
          ":measured_I=" + str(vals.get("input_i", TARGET_LUFS))
          + ":measured_TP=" + str(vals.get("input_tp", TARGET_TP))
          + ":measured_LRA=" + str(vals.get("input_lra", 11))
          + ":measured_thresh=" + str(vals.get("input_tp", TARGET_TP))
          + ":linear=true:print_format=summary")
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", raw, "-af", ln,
         "-ar", "48000", "-ac", "2", mix_wav])
    os.remove(raw)
    lufs, tp = measure(mix_wav)
    report = {
        "run_id": a.run_id, "voice": voice, "voice_seconds": round(dur, 3),
        "music": os.path.basename(bed) if os.path.isfile(bed) else None,
        "sfx_cues": len(used_cues),
        "sfx_gain_db": a.sfx_gain_db,
        "music_gain_db": a.music_gain_db,
        "voice_gain_db": a.voice_gain_db,
        "voice_compress": a.voice_compress,
        "glue": a.glue,
        "cue_relative": a.cue_relative,
        "cue_gains": [{"shot": c["shot"], **t} for c, t in zip(cues, targets)][:40] if targets else [],
        "sfx_files": sorted({c["file"] for c in used_cues}),
        "mix": mix_wav,
        "measured_integrated_lufs": lufs, "measured_true_peak_dbtp": tp,
        "target_lufs": TARGET_LUFS, "target_true_peak_dbtp": TARGET_TP,
    }
    json.dump(report, open(os.path.join(mix_dir, "mix_report.json"), "w"), indent=1)

    video = a.video
    if not video:
        outdir = os.path.join(rdir, "out")
        if os.path.isdir(outdir):
            mps = sorted(f for f in os.listdir(outdir) if f.endswith(".mp4"))
            video = os.path.join(outdir, mps[0]) if mps else ""
    if video and os.path.isfile(video):
        vout = os.path.join(out_dir, a.out + "-voiced.mp4")
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", video, "-i", mix_wav,
             "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
             "-ar", "48000", "-shortest", "-movflags", "+faststart", vout])
        report["voiced_video"] = vout
        report["voiced_video_bytes"] = os.path.getsize(vout)
        json.dump(report, open(os.path.join(mix_dir, "mix_report.json"), "w"), indent=1)
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
