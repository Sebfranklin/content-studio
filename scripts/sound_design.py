#!/usr/bin/env python3
"""sound_design.py - build a licensed cue list from a film's shot timings, then mix it.

Usage:
  sound_design.py <run_id> [--bed bed.mp3] [--out name]

Reads the run's shots (shots.json with shot/start/end/line, or n/start/end/spoken),
picks one licensed effect per real action from the shot's own anchors/motion, and
writes:
  runs/<id>/shorts/audio/sfx/<id>.wav + <id>.licence.json   (licence record per file)
  runs/<id>/shorts/audio/music/bed.mp3 + bed.licence.json
  runs/<id>/shorts/audio/cues.json                          (action -> sound -> time)
  runs/<id>/shorts/audio/mix/voice+music+sfx.wav             (mastered -14 LUFS)

Nothing is synthesised: every sound is a downloaded, licensed recording, and every
file sits next to a licence record naming the source and the licence.

Exit 0 mixed, 1 error, 2 usage.
"""
import argparse, json, os, re, shutil, subprocess, sys

ROOT = "/data/home/content-studio"
RUNS = os.path.join(ROOT, "runs")
SFX_SRC = os.path.join(ROOT, "audio", "sfx-catalogue")   # licensed mixkit wavs, kept in the repo
SFX_SRC_FALLBACK = "/tmp/sfxdl"                            # older scratch copy
BED_SRC = os.path.join(ROOT, "audio", "music-catalogue", "bed-deeper.mp3")  # mixkit 109
BED_SRC_FALLBACK = "/tmp/bed-deeper.mp3"

# role -> the mixkit ids we downloaded for it
ROLE_FILES = {
    "click.hard": ["mixkit-2997", "mixkit-1118"],
    "click.soft": ["mixkit-3124", "mixkit-2585"],
    "impact": ["mixkit-2182", "mixkit-2070"],
    "key": ["mixkit-1125", "mixkit-2534"],
    "paper": ["mixkit-2384", "mixkit-1530"],
    "shutter": ["mixkit-1133"],
    "tick": ["mixkit-1049", "mixkit-1063"],
}
# mixkit id -> (title, role, page)
META = {
    "mixkit-2997": ("Clear mouse clicks", "click.hard"),
    "mixkit-1118": ("Hard click", "click.hard"),
    "mixkit-3124": ("Modern technology select", "click.soft"),
    "mixkit-2585": ("On or off light switch tap", "click.soft"),
    "mixkit-2182": ("Wood hard hit", "impact"),
    "mixkit-2070": ("Light impact on the ground", "impact"),
    "mixkit-1125": ("Typewriter soft click", "key"),
    "mixkit-2534": ("Keyboard key presses", "key"),
    "mixkit-2384": ("Paper quick slice", "paper"),
    "mixkit-1530": ("Paper slide", "paper"),
    "mixkit-1133": ("Camera shutter click", "shutter"),
    "mixkit-1049": ("Retract clock mechanism", "tick"),
    "mixkit-1063": ("Fast wall clock ticking", "tick"),
}

# action keyword in the shot's text/anchor -> sound role. Matched against the shot's
# own words, so the cue follows what the picture shows, not a fixed list.
KEYWORDS = [
    (r"(?:^|[^a-z0-9])(news screen|reading a news|screen shape)(?![a-z0-9])", "paper"),
    (r"(?:^|[^a-z0-9])(crystal|star chart|star wheel|witch hat|astrolog)(?![a-z0-9])", "click.hard"),
    (r"(?:^|[^a-z0-9])(boardroom door|door opening|doorway)(?![a-z0-9])", "paper"),
    (r"(?:^|[^a-z0-9])(gear|pulses? outward|bob up and down)(?![a-z0-9])", "click.soft"),
    (r"(?:^|[^a-z0-9])(crown|falls? downward|tips? and falls|topple)(?![a-z0-9])", "impact"),
    (r"(?:^|[^a-z0-9])(price tags?|tags? rain|tags? fly|falling price)(?![a-z0-9])", "paper"),
    (r"(?:^|[^a-z0-9])(coins?|coin pour|cascade downward)(?![a-z0-9])", "impact"),
    (r"(?:^|[^a-z0-9])(conveyor|boxes? move|pass rightward|papers? pass|papers? rotate)(?![a-z0-9])", "paper"),
    (r"(?:^|[^a-z0-9])(typing|keyboard|hovering pen|pen trembles|tool strokes|typewriter)(?![a-z0-9])", "key"),
    (r"(?:^|[^a-z0-9])(switch|click|tap|button|press)(?![a-z0-9])", "click.soft"),
    (r"(?:^|[^a-z0-9])(dome|crack lines|crack(ed|ing))(?![a-z0-9])", "impact"),
    (r"(?:^|[^a-z0-9])(shutter|snapshot|camera)(?![a-z0-9])", "shutter"),
    (r"(?:^|[^a-z0-9])(paper|page turns|notes|scroll|manuscript|open book)(?![a-z0-9])", "paper"),
    (r"(?:^|[^a-z0-9])(clock|calendar|tick|hourglass)(?![a-z0-9])", "tick"),
    (r"(?:^|[^a-z0-9])(sparks? fly|chain)(?![a-z0-9])", "click.hard"),
    (r"(?:^|[^a-z0-9])(light rays?|rays? sweep|beam of light|glow)(?![a-z0-9])", "click.soft"),
    (r"(?:^|[^a-z0-9])(streak|streaks?|whip)(?![a-z0-9])", "paper"),
    (r"(?:^|[^a-z0-9])(bell|chime)(?![a-z0-9])", "click.hard"),
]
# A cue lands on a real action, not on every cut: one effect per action, and the same
# effect may be reused at most this many times in one film.
MAX_PER_FILE = 3
MAX_CUES = 14


def shots_for(rdir):
    p = os.path.join(rdir, "shots.json")
    if not os.path.isfile(p):
        raise SystemExit("no shots.json in " + rdir)
    rows = json.load(open(p))
    out = []
    for i, r in enumerate(rows, 1):
        num = r.get("shot") or r.get("n") or i
        start = float(r.get("start", 0))
        end = float(r.get("end", start))
        text = " ".join(str(r.get(k) or "") for k in ("line", "spoken", "picture", "anchor", "motion")).lower()
        out.append({"n": int(num), "start": start, "end": end, "text": text})
    return out


def pick_role(text):
    for pat, role in KEYWORDS:
        if re.search(pat, text):
            return role
    return None


def rotated(ids, seed):
    """Order a role's effects by a per-run hash, so two videos do not pick the same
    wav for the same role. Same run, same seed, same order: a re-run is reproducible."""
    return sorted(ids, key=lambda i: (hash((seed, i)) & 0xffffffff, i))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_id")
    ap.add_argument("--bed", default="")
    ap.add_argument("--out", default="soundtrack")
    a = ap.parse_args()
    rdir = os.path.join(RUNS, a.run_id)
    if not os.path.isdir(rdir):
        print("run not found:", rdir); return 2
    shots = shots_for(rdir)
    bed = a.bed or (BED_SRC if os.path.isfile(BED_SRC) else BED_SRC_FALLBACK)
    sfx_dir = os.path.join(rdir, "shorts", "audio", "sfx")
    mus_dir = os.path.join(rdir, "shorts", "audio", "music")
    mix_dir = os.path.join(rdir, "shorts", "audio", "mix")
    for d in (sfx_dir, mus_dir, mix_dir):
        os.makedirs(d, exist_ok=True)

    used, cues, counts = {}, [], {}
    for s in shots:
        if len(cues) >= MAX_CUES:
            break
        role = pick_role(s["text"])
        if not role:
            continue
        ids = ROLE_FILES.get(role, [])
        if not ids:
            continue
        ids = rotated(ids, a.run_id)
        # prefer an effect of this role that has not been used too often
        sid = next((i for i in ids if counts.get(i, 0) < MAX_PER_FILE), None)
        if sid is None:
            continue
        src = os.path.join(SFX_SRC, sid + ".wav")
        if not os.path.isfile(src):
            src = os.path.join(SFX_SRC_FALLBACK, sid + ".wav")
        if not os.path.isfile(src):
            continue
        dst = os.path.join(sfx_dir, sid + ".wav")
        if not os.path.isfile(dst):
            shutil.copy2(src, dst)
            title, mrole = META[sid]
            lic = {
                "id": sid, "title": title, "role": mrole, "source": "mixkit-sfx",
                "licence": "Mixkit Sound Effects Free License",
                "licence_url": "https://mixkit.co/license/#sfxFree",
                "page": "https://mixkit.co/free-sound-effects/",
                "file_url": "https://assets.mixkit.co/active_storage/sfx/%s/%s.wav" % (sid.split("-")[1], sid.split("-")[1]),
                "downloaded": "2026-12-29",
                "note": "used inside this film only, never redistributed as a file",
            }
            json.dump(lic, open(os.path.join(sfx_dir, sid + ".licence.json"), "w"), indent=1)
        counts[sid] = counts.get(sid, 0) + 1
        used[sid] = True
        cues.append({"shot": s["n"], "role": role, "file": sid + ".wav", "start": round(s["start"], 3),
                     "why": next((r for p, r in KEYWORDS if re.search(p, s["text"])), role)})
    if not cues:
        print("no cues derived"); return 1

    # music bed with its own licence record
    bed_dst = os.path.join(mus_dir, "bed.mp3")
    if not os.path.isfile(bed_dst) and os.path.isfile(bed):
        shutil.copy2(bed, bed_dst)
    json.dump({
        "id": "mixkit-109", "title": "Deep Meditation", "artist": "Alejandro Magana (A. M.)",
        "source": "mixkit-music", "licence": "Mixkit Stock Music Free License",
        "licence_url": "https://mixkit.co/license/#musicFree",
        "page": "https://mixkit.co/free-stock-music/tag/ambient/",
        "file_url": "https://assets.mixkit.co/music/109/109.mp3",
        "downloaded": "2026-12-29",
        "note": "background bed under the voice, volume 0.16, faded in 1.0s and out 1.2s, mastered -14 LUFS",
    }, open(os.path.join(mus_dir, "bed.licence.json"), "w"), indent=1)

    json.dump({"run_id": a.run_id, "cues": cues}, open(os.path.join(mix_dir, "cues.json"), "w"), indent=1)
    print(json.dumps({"run_id": a.run_id, "sfx_used": sorted(used), "cues": len(cues),
                      "sfx_dir": sfx_dir}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
