#!/usr/bin/env python3
"""encode_video.py - encode video high-resolution with low file size.

Usage:
  encode_video.py --video silent.mp4 [--audio mix.wav] --out out.mp4
                  [--codec hevc|av1|h264] [--crf 28] [--preset medium]
                  [--scale 1080:1920]

Why: H.265/HEVC and AV1 keep 1080p sharp at a fraction of H.264 size.
Prints one RESULT line with codec, size, bitrate and probes the output.
Exit 0 ok, 1 encode or probe failure, 3 output over the size budget (still written).

Size budget: the raw Videen render is ~115 MB for 105s; delivering that un-encoded is the
failure this exists to prevent. --max-mb defaults to 25 MB for a 1080p main. An over-budget
output exits 3 so a caller cannot hand it over as finished.
"""
import argparse, json, os, subprocess, sys

def probe(path):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration,size,bit_rate:stream=codec_name,width,height,r_frame_rate,nb_frames",
        "-of", "json", path], text=True)
    return json.loads(out)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--audio")
    ap.add_argument("--out", required=True)
    ap.add_argument("--codec", choices=["hevc", "av1", "h264"], default="hevc")
    ap.add_argument("--crf", type=float, default=None)
    ap.add_argument("--preset", default="medium")
    ap.add_argument("--scale")
    ap.add_argument("--max-mb", type=float, default=25.0)
    a = ap.parse_args()
    crf = a.crf if a.crf is not None else {"hevc": 28, "av1": 34, "h264": 23}[a.codec]
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", a.video]
    if a.audio:
        cmd += ["-i", a.audio, "-map", "0:v:0", "-map", "1:a:0"]
    else:
        cmd += ["-map", "0:v:0", "-an"]
    cmd += ["-c:v"]
    if a.codec == "hevc":
        cmd += ["libx265", "-preset", a.preset, "-crf", str(crf), "-tag:v", "hvc1",
                "-x265-params", "log-level=error", "-pix_fmt", "yuv420p"]
    elif a.codec == "av1":
        preset = a.preset if a.preset.isdigit() else "8"
        cmd += ["libsvtav1", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p"]
    else:
        cmd += ["libx264", "-preset", a.preset, "-crf", str(crf), "-pix_fmt", "yuv420p"]
    if a.scale:
        cmd += ["-vf", "scale=" + a.scale]
    if a.audio:
        cmd += ["-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-shortest"]
    cmd += ["-movflags", "+faststart", a.out]
    r = subprocess.run(cmd)
    if r.returncode != 0 or not os.path.isfile(a.out):
        print(json.dumps({"ok": False, "error": "ffmpeg failed"}))
        return 1
    meta = probe(a.out)
    fmt = meta.get("format", {})
    size = int(fmt.get("size", 0))
    dur = float(fmt.get("duration", 0) or 0)
    kbps = round((size * 8) / 1000 / dur, 1) if dur else 0
    vstream = next((s for s in meta.get("streams", []) if s.get("width")), {})
    size_mb = round(size / 1024 / 1024, 2)
    over = size_mb > a.max_mb
    print(json.dumps({
        "ok": not over, "over_budget": over, "budget_mb": a.max_mb, "out": a.out, "codec": a.codec, "crf": crf,
        "size_bytes": size, "size_mb": size_mb,
        "duration_s": round(dur, 3), "bitrate_kbps": kbps,
        "width": vstream.get("width"), "height": vstream.get("height"),
        "frames": vstream.get("nb_frames"),
    }))
    return 3 if over else 0

if __name__ == "__main__":
    sys.exit(main())
