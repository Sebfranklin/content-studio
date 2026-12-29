#!/usr/bin/env python3
"""tts.py - the voice track, and the word timings the captions are built from.

Usage:
  tts.py <run_id> [--text-file 07_tts.txt] [--voice aai-irwin] [--speed 1.0]
  tts.py <run_id> --words-only          # re-align an existing vo-final.mp3

AssemblyAI Text-to-Speech for the audio, AssemblyAI transcription for the word
boundaries. Nothing is estimated: the caption highlight follows `words[].start/end`
from the transcript of the same audio file that ships.

Writes runs/<id>/audio/vo-final.mp3 and runs/<id>/audio/stt-words.json, plus a
receipt (audio/tts_report.json) with voice, characters billed and measured wpm.
Exit 0 ok, 1 failure, 2 usage.
"""
import argparse, json, os, re, subprocess, sys, time, urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNS = os.path.join(ROOT, "runs")
TTS_URL = "https://tts.us.assemblyai.com/v1/speech"
STT_URL = "https://api.assemblyai.com/v2/transcript"
UPLOAD_URL = "https://api.assemblyai.com/v2/upload"
DEFAULT_VOICE = "aai-irwin"          # older American male, deep, storytelling
WPM_TARGET = (170, 200)


def key():
    for path in (os.environ.get("DSH_ENV", os.path.expanduser("~/.dsh/.env")),
                 os.path.expanduser("~/.dsh/.credentials.yaml")):
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            for line in f:
                m = re.match(r"^\s*(?:export\s+)?ASSEMBLYAI_API_KEY\s*[:=]\s*(.+)$", line.strip())
                if m:
                    return m.group(1).strip().strip('"').strip("'")
    return os.environ.get("ASSEMBLYAI_API_KEY", "")


def _req(url, data=None, headers=None, method=None, raw=False):
    h = dict(headers or {})
    body = data
    if isinstance(data, dict):
        body = json.dumps(data).encode()
        h.setdefault("content-type", "application/json")
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    with urllib.request.urlopen(req, timeout=180) as r:
        blob = r.read()
    return blob if raw else json.loads(blob.decode() or "{}")


def speak(text, voice, k):
    blob = _req(TTS_URL, {"text": text, "voice_id": voice, "container": "wav",
                          "sample_rate": 24000, "stream": False},
                {"authorization": k}, raw=True)
    if len(blob) < 2000:
        raise SystemExit("TTS returned %d bytes, not audio" % len(blob))
    return blob


def to_mp3(wav_bytes, out_path):
    tmp = out_path + ".wav"
    with open(tmp, "wb") as f:
        f.write(wav_bytes)
    p = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-codec:a", "libmp3lame",
                        "-b:a", "160k", out_path], capture_output=True, text=True)
    os.remove(tmp)
    if p.returncode != 0:
        raise SystemExit("ffmpeg could not make the mp3: " + p.stderr[-300:])


def upload(path, k):
    with open(path, "rb") as f:
        blob = f.read()
    r = _req(UPLOAD_URL, blob, {"authorization": k, "content-type": "application/octet-stream"})
    return r["upload_url"]


def span_close_to_file(words, audio_path):
    """True when dividing start/end by 1000 lands nearer the file length (i.e. ms)."""
    last = max(float(w.get("end") or 0) for w in words)
    real = duration(audio_path) or 0.0
    if not real:
        return last > real * 50
    as_ms = abs(last / 1000.0 - real)
    as_s = abs(last - real)
    return as_ms < as_s


def words_for(audio_path, k, poll_seconds=4, timeout_seconds=600):
    url = upload(audio_path, k)
    job = _req(STT_URL, {"audio_url": url, "word_boost": []}, {"authorization": k})
    tid = job["id"]
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        got = _req("%s/%s" % (STT_URL, tid), headers={"authorization": k})
        if got.get("status") == "completed":
            words = got.get("words") or []
            # AssemblyAI has shipped both ms and seconds for start/end. Decide from the
            # data, not from a version note: whichever reading lands nearer the file's
            # real length is the one in use.
            if words:
                scale = 1000.0 if span_close_to_file(words, audio_path) else 1.0
            else:
                scale = 1000.0
            return [{"text": w["text"], "start": w["start"] / scale, "end": w["end"] / scale}
                    for w in words], got.get("text", "")
        if got.get("status") == "error":
            raise SystemExit("transcription failed: " + str(got.get("error"))[:300])
        time.sleep(poll_seconds)
    raise SystemExit("transcription did not finish in %ds" % timeout_seconds)


def duration(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", path], capture_output=True, text=True)
    try:
        return float(p.stdout.strip())
    except Exception:
        return 0.0


def clean_for_speech(text):
    """The script as spoken: no markdown fences, no ticket headers, one paragraph."""
    lines = [l.strip() for l in text.splitlines()]
    keep = [l for l in lines if l and not l.startswith("#") and not l.startswith("---")]
    return " ".join(keep)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_id")
    ap.add_argument("--text-file", default="")
    ap.add_argument("--voice", default=DEFAULT_VOICE)
    ap.add_argument("--speed", type=float, default=1.0,
                    help="time-stretch with atempo after synthesis; 1.0 keeps the voice natural")
    ap.add_argument("--words-only", action="store_true",
                    help="skip synthesis, re-align an existing audio/vo-final.mp3")
    a = ap.parse_args()
    rdir = os.path.join(RUNS, a.run_id)
    if not os.path.isdir(rdir):
        print("run not found:", rdir)
        return 2
    k = key()
    if not k:
        print("ASSEMBLYAI_API_KEY is not set; it is in ~/.dsh/.credentials.yaml")
        return 1
    aud = os.path.join(rdir, "audio")
    os.makedirs(aud, exist_ok=True)
    vo = os.path.join(aud, "vo-final.mp3")
    report_path = os.path.join(aud, "tts_report.json")
    chars = 0

    if not a.words_only:
        src = a.text_file or os.path.join(rdir, "07_tts.txt")
        if not os.path.isfile(src):
            print("no script to speak:", src)
            return 1
        text = clean_for_speech(open(src, encoding="utf-8").read())
        if len(text) < 40:
            print("script is too short to speak (%d chars)" % len(text))
            return 1
        chars = len(text)
        wav = speak(text, a.voice, k)
        to_mp3(wav, vo)
        if a.speed and abs(a.speed - 1.0) > 0.01:
            sped = vo + ".speed.mp3"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vo, "-filter:a",
                            "atempo=%.3f" % a.speed, "-b:a", "160k", sped], check=True)
            os.replace(sped, vo)

    if not os.path.isfile(vo):
        print("no audio to align:", vo)
        return 1

    words, transcript = words_for(vo, k)
    if not words:
        print("transcription returned no words; captions would be empty")
        return 1
    # `timing` is not decoration: run_layout converts a file it cannot date, and any
    # word list ending past 60s is read as milliseconds and divided by 1000 again.
    json.dump({"run_id": a.run_id, "timing": "seconds", "count": len(words),
               "audio": vo, "words": words, "text": transcript},
              open(os.path.join(aud, "stt-words.json"), "w"), indent=1, ensure_ascii=False)

    secs = duration(vo)
    wpm = round(len(words) / (secs / 60.0), 1) if secs else 0
    report = {"run_id": a.run_id, "voice": a.voice, "speed": a.speed,
              "characters": chars, "seconds": round(secs, 2), "words": len(words),
              "wpm": wpm, "wpm_target": list(WPM_TARGET),
              "in_target": WPM_TARGET[0] <= wpm <= WPM_TARGET[1],
              "audio": vo, "words_file": os.path.join(aud, "stt-words.json")}
    json.dump(report, open(report_path, "w"), indent=1)
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
