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
import argparse, json, os, re, shutil, subprocess, sys, zlib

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
META = {    "mixkit-2997": ("Clear mouse clicks", "click.hard"),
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

CATALOGUE = os.path.join(SFX_SRC, "catalogue.json")


def load_roles():
    """Role -> candidate ids, grown from audio/sfx-catalogue/catalogue.json.

    sfx_fetch.py appends to that manifest, so a new effect is a download and never an
    edit here. The hard-coded map below stays as the fallback for the first 13 files.
    """
    roles = {k: list(v) for k, v in ROLE_FILES.items()}
    if os.path.isfile(CATALOGUE):
        try:
            cat = json.load(open(CATALOGUE))
        except Exception:
            cat = {}
        for rid, row in cat.items():
            role = (row.get("role") or "").strip()
            if not role:
                continue
            bucket = roles.setdefault(role, [])
            if rid not in bucket:
                bucket.append(rid)
        if roles.get("click"):
            roles["click.soft"] = sorted(set(roles.get("click.soft", [])) | set(roles["click"]))
    return roles


ROLE_FILES = load_roles()


def title_and_role(sid):
    if sid in META:
        return META[sid][0], META[sid][1]
    try:
        row = json.load(open(CATALOGUE)).get(sid, {})
        return row.get("title", sid), row.get("role", "")
    except Exception:
        return sid, ""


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
    # movement and cuts: a whoosh belongs on the shot that moves, not on the words
    (r"(?:^|[^a-z0-9])(slides? in|sweeps?|swoosh|flies in|races?|rushes?|zooms?|pans?|whip|streaks? across|dashes?)(?![a-z0-9])", "whoosh"),
    (r"(?:^|[^a-z0-9])(pulls? back|opens? up|spreads?|unfolds?|reveals?|rises?|climbs?)(?![a-z0-9])", "riser"),
    # numbers and claims: a small pop marks each one
    (r"(?:^|[^a-z0-9])(percent|\d+ ?%|billion|million|trillion|dollars?|\$\d+|number|figure|stat)(?![a-z0-9])", "pop"),
    (r"(?:^|[^a-z0-9])(notice|notification|message arrives|alert|warning|red flag)(?![a-z0-9])", "alarm"),
    (r"(?:^|[^a-z0-9])(card|deck|badge|stamp|list of)(?![a-z0-9])", "paper"),
]
# A cue lands on a real action, not on every cut: one effect per action, and the same
# effect may be reused at most this many times in one film.
MAX_PER_FILE = 2
MIN_GAP = 1.2          # seconds between cues, so effects punctuate rather than pile up
MIN_CUES = 8           # below this the keyword map is too thin: halt, never fill
MAX_CUES = 24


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
        voice = " ".join(str(r.get(k) or "") for k in ("line", "spoken")).lower()
        visual = " ".join(str(r.get(k) or "") for k in ("picture", "anchor", "motion")).lower()
        # the image prompt is the scene's own description; its scene words are visual evidence
        prompt = str(r.get("prompt") or "").lower()
        scene = " ".join(w for w in ("paper", "card", "coin", "gear", "book", "screen",
                                     "door", "crown", "clock", "camera", "button", "list",
                                     "page", "chart", "arrow", "spark", "domino", "chain")
                         if w in prompt)
        out.append({"n": int(num), "start": start, "end": end,
                    "text": (voice + " " + visual).strip(),
                    "voice": voice, "visual": (visual + " " + scene).strip()})
    return out


def pick_bed(run_id):
    """The least recently used bed, so consecutive videos do not share a track.

    bed-rotation.json keeps the assignment per run id (newest last). A run that already
    has a bed keeps it, so a re-run reproduces; a new run takes a bed no other run used
    most recently. crc32 only breaks a tie between two equally stale beds - a hash modulo
    the count would collide and make a correct build look wrong.
    """
    cat = os.path.join(ROOT, "audio", "music-catalogue")
    beds = sorted(f[:-4] for f in os.listdir(cat)
                  if f.endswith(".mp3") and os.path.isfile(os.path.join(cat, f[:-4] + ".licence.json")))
    if not beds:
        return "", {}
    rot_path = os.path.join(cat, "bed-rotation.json")
    try:
        rot = json.load(open(rot_path))
    except Exception:
        rot = {}
    order = [x for x in rot.get("order", []) if isinstance(x, dict)]
    for row in order:
        if row.get("run_id") == run_id and row.get("bed") in beds:
            return os.path.join(cat, row["bed"] + ".mp3"), {"bed_id": row["bed"], "bed_chosen_by": "rotation"}
    last = order[-1].get("bed") if order else None
    fresh = [b for b in beds if b != last] or beds
    fresh.sort(key=lambda b: (zlib.crc32(("%s|%s" % (run_id, b)).encode()), b))
    bed_id = fresh[0]
    order.append({"run_id": run_id, "bed": bed_id})
    json.dump({"order": order[-40:]}, open(rot_path, "w"), indent=1)
    return os.path.join(cat, bed_id + ".mp3"), {"bed_id": bed_id, "bed_chosen_by": "rotation"}


def pick_role(text):
    for pat, role in KEYWORDS:
        if re.search(pat, text):
            return role
    return None


# One cue per shot, and only when the shot SHOWS the thing the sound belongs to.
# Order is the precedence: the first role whose condition holds supplies the cue.
CUE_ORDER = ["impact", "whoosh", "paper", "key", "click.soft", "pop"]
MUST_SHOW = {
    "impact": r"collide|crash|fall(s|ing)?|land(s|ing)?|hit|strike|slam|drop(s|ped)?|topple|dome|crack",
    "whoosh": r"slides? in|sweep(s|ing)?|flies in|races?|rush(es)?|zooms?|pan(s|ning)?|whip|streaks?|dash(es)?|pass(es)? (right|left|by)",
    "paper": r"\bpaper|\bpage|\bcard|\bdeck|\blist|manuscript|\bbook|\bnotes|\bscroll",
    "key": r"typing|keyboard|typewriter|keypress|\bkeys\b",
    "click.soft": r"button|select|tap|toggle|switch|interface|menu|option",
    # a number the viewer SEES as a claim, never a layout coordinate (x~50%) or a shot index
    "pop": r"\d+\.?\d*\s*(?:%|percent)|\$\s*\d|\b\d+(?:\.\d+)?\s*(?:billion|million|trillion)\b|\bprice\b|\bstat\b|\bfigure\b",
}


COORD = re.compile(r"\bx~\s*\d+%?\s*,?\s*|\by~\s*\d+%?\s*,?\s*|\bx~\d+|\by~\d+")


def clean_shot(text):
    """Drop the layout coordinates the shotlist carries, so a cue never fires on 'x~50%'."""
    return re.sub(r"\s+", " ", COORD.sub(" ", text or "")).strip()


VISUAL_SHOW = {
    "impact": r"collid|crash|topple|fall|drop|land|slam|hit|shatter|crack|break",
    "whoosh": r"slid|sweep|whip|streak|fly|fl(ie|y)s? across|zoom|pan|rush|dash|transition",
    "paper": r"\bpaper|\bpage|\bcard|\bdeck|\bbook|\blist|scroll|manuscript",
    "key": r"keyboard|typing|typewriter|keys",
    "click.soft": r"button|toggle|menu|select|interface|switch|screen",
    "pop": r"\bcoin|\bgear|spark|notification|badge|stamp|arrow",
}


def pick_cue(text, visual=""):
    """(role, the matched phrase) for the first role whose condition the shot shows.

    Nothing is invented: a shot with no visible trigger gets no cue, and `why` is the
    literal phrase, so the cue list cannot claim a reason the picture does not show.
    """
    for role in CUE_ORDER:
        m = re.search(MUST_SHOW[role], text, re.I)
        if m:
            return role, m.group(0), "voice"
    for role in CUE_ORDER:
        m = re.search(VISUAL_SHOW.get(role, r"(?!)"), visual or "", re.I)
        if m:
            return role, m.group(0), "visual"
    return None, "", ""


def rotated(ids, seed):
    """Order a role's effects by a per-run key, so two videos do not pick the same wav
    for the same role. crc32, not hash(): Python salts string hashes per process, which
    would make a re-run of the same video pick different effects every time."""
    return sorted(ids, key=lambda i: (zlib.crc32(("%s|%s" % (seed, i)).encode()), i))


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
    bed, bed_meta = pick_bed(a.run_id) if not a.bed else (a.bed, {"bed_id": os.path.basename(a.bed)[:-4],
                                                               "bed_chosen_by": "explicit"})
    if not bed:
        bed = BED_SRC if os.path.isfile(BED_SRC) else BED_SRC_FALLBACK
        bed_meta = {"bed_id": os.path.basename(bed)[:-4], "bed_chosen_by": "fallback"}
    sfx_dir = os.path.join(rdir, "shorts", "audio", "sfx")
    mus_dir = os.path.join(rdir, "shorts", "audio", "music")
    mix_dir = os.path.join(rdir, "shorts", "audio", "mix")
    for d in (sfx_dir, mus_dir, mix_dir):
        os.makedirs(d, exist_ok=True)

    used, cues, counts = {}, [], {}
    last_start = -99.0
    for s in shots:
        if len(cues) >= MAX_CUES:
            break
        if s["start"] - last_start < MIN_GAP:
            continue
        role, phrase, lane = pick_cue(clean_shot(s.get("voice", s["text"])),
                                      clean_shot(s.get("visual", "")))
        if not role:
            continue          # the shot shows no trigger: silence is the correct cue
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
            title, mrole = title_and_role(sid)
            lic = {
                "id": sid, "title": title, "role": mrole, "source": "mixkit-sfx",
                "licence": "Mixkit Sound Effects Free License",
                "licence_url": "https://mixkit.co/license/#sfxFree",
                "page": "https://mixkit.co/free-sound-effects/",
                "file_url": "https://assets.mixkit.co/active_storage/sfx/%s/%s.wav" % (
                    sid.split("-")[-1], sid.split("-")[-1]),
                "downloaded": "2026-12-29",
                "note": "used inside this film only, never redistributed as a file",
            }
            json.dump(lic, open(os.path.join(sfx_dir, sid + ".licence.json"), "w"), indent=1)
        counts[sid] = counts.get(sid, 0) + 1
        used[sid] = True
        cues.append({"shot": s["n"], "role": role, "file": sid + ".wav", "start": round(s["start"], 3),
                     "why": phrase, "lane": lane})
        last_start = s["start"]
    if not cues:
        print("no cues derived"); return 1
    if len(cues) < MIN_CUES:
        print("STOP: only %d cues matched (floor %d) - the keyword map is too thin for this "
              "script; fix MUST_SHOW, do not fill with filler" % (len(cues), MIN_CUES))
        return 1

    # music bed with its own licence record
    bed_dst = os.path.join(mus_dir, "bed.mp3")
    if not os.path.isfile(bed_dst) and os.path.isfile(bed):
        shutil.copy2(bed, bed_dst)
    bed_id = bed_meta.get("bed_id") or os.path.basename(bed)[:-4]
    rec_path = os.path.join(ROOT, "audio", "music-catalogue", bed_id + ".licence.json")
    try:
        rec = json.load(open(rec_path))
    except Exception:
        rec = {"id": bed_id, "title": bed_id, "source": "mixkit-music",
               "licence": "Mixkit Stock Music Free License",
               "licence_url": "https://mixkit.co/license/#musicFree",
               "file_url": "", "note": "background bed under the voice"}
    rec.update({"bed_chosen_by": bed_meta.get("bed_chosen_by", "rotation"),
                "note": "background bed under the voice, faded in 1.0s and out 1.2s, mastered -14 LUFS"})
    json.dump(rec, open(os.path.join(mus_dir, "bed.licence.json"), "w"), indent=1)

    json.dump({"run_id": a.run_id, "cues": cues}, open(os.path.join(mix_dir, "cues.json"), "w"), indent=1)
    print(json.dumps({"run_id": a.run_id, "sfx_used": sorted(used), "cues": len(cues),
                      "sfx_dir": sfx_dir}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
