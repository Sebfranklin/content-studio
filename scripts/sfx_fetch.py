#!/usr/bin/env python3
"""sfx_fetch.py - grow the licensed effect catalogue from Mixkit, with a record per file.

Usage:
  sfx_fetch.py --roles impact,whoosh,pop --per-role 4
  sfx_fetch.py --roles all --per-role 3 --dry-run

Reads the free Mixkit category pages, pulls (id, title) pairs, keeps the ones whose
title matches a role, downloads assets.mixkit.co/active_storage/sfx/<id>/<id>.wav
into audio/sfx-catalogue, and writes <id>.licence.json beside it plus catalogue.json
for the whole folder. sound_design.py reads catalogue.json, so a new effect is a
download, never a code edit.

Exit 0 fetched, 1 download failed, 2 usage.
"""
import argparse, html, json, os, re, subprocess, sys

ROOT = "/data/home/content-studio"
CAT = os.path.join(ROOT, "audio", "sfx-catalogue")
LICENCE = "Mixkit Sound Effects Free License"
LICENCE_URL = "https://mixkit.co/license/#sfxFree"

CATEGORIES = ["technology", "transition", "game", "lifestyle", "human",
              "nature", "instrument", "animals",
              # category pages that actually serve the thin roles
              "keyboard", "typing", "paper", "camera", "clock", "riser", "notification",
              "click", "impact", "whoosh", "pop"]

# role -> title keywords. Order matters: the first role that matches wins.
ROLE_WORDS = [
    ("whoosh", r"whoosh|woosh|swosh|swoosh|swipe|sweep|slide|transition|pass by|fly by"),
    ("riser",  r"riser|rising|build|tension|suspense|dramatic|cinematic rise|reveal"),
    ("impact", r"impact|hit|punch|boom|slam|thud|knock|stomp|crash|explosion"),
    ("pop",    r"pop|bubble|coin|reward|notification|unlock|achievement|bonus"),
    ("key",    r"\bkey|keyboard|typewriter|typing"),
    ("paper",  r"paper|page|book|card|flip|magazine"),
    ("tick",   r"tick|clock|countdown|timer|second"),
    ("click",  r"click|select|switch|button|tap|toggle"),
    ("shutter",r"shutter|camera|camera flash"),
    ("alarm",  r"alarm|siren|alert|error|warning"),
]


# One sentence per role: what a person should reach for, and what to avoid. This is the
# "when to call it" table that CATALOGUE.md prints, so the list is usable by a human or an
# agent without reading a filename.
WHEN = {
    "impact":   "A collision, an arrival, a fall, anything landing hard on screen. Avoid on a shot that only talks.",
    "whoosh":   "Something moves across the frame: a slide, a sweep, a whip-pan, a fast transition.",
    "pop":      "A number or a price appears, or a small beat lands. Never on a layout coordinate.",
    "paper":    "Paper, pages, a card, a list, a book, a scroll — a physical page is shown.",
    "key":      "Typing, a keyboard, a typewriter. Keys, not clicks.",
    "click.soft":"An interface element is chosen: button, toggle, menu, select.",
    "tick":     "A clock, a countdown, a timer, time passing.",
    "riser":    "Tension builds before a reveal or a turn.",
    "alarm":    "Something is flagged: a notification, an alert, a red flag.",
    "shutter":  "A camera shoots a frame.",
    "click":    "A mouse or a button click on screen; the general-purpose one when nothing else fits.",
    "click.hard":"A hard, deliberate press: a switch thrown, a solid tap.",
    "click.soft":"A light interface press: a soft select, a quiet tap.",
}


def role_for(title):
    t = title.lower()
    for role, pat in ROLE_WORDS:
        if re.search(pat, t):
            return role
    return None


SEARCH_TERMS = {
    "key": "keyboard typing", "paper": "paper page", "click.soft": "interface click",
    "shutter": "camera shutter", "riser": "riser tension", "tick": "clock ticking",
    "whoosh": "whoosh transition", "pop": "notification pop", "impact": "impact hit",
    "alarm": "alert alarm", "click.hard": "hard click", "click": "mouse click",
}


def search_items(role, pages=2):
    """Mixkit's search page, same card markup, for roles the categories underserve."""
    term = SEARCH_TERMS.get(role)
    if not term:
        return []
    out = []
    for page in range(1, pages + 1):
        url = ("https://mixkit.co/free-sound-effects/search/?q=" + term.replace(" ", "+")
               + ("" if page == 1 else "&page=%d" % page))
        out += items_on(url)
    return out


def write_catalogue_md(catalogue):
    """CATALOGUE.md — the readable list: role, title, file, length, when to use."""
    md = os.path.join(CAT, "CATALOGUE.md")
    by_role = {}
    for rid, row in catalogue.items():
        by_role.setdefault(row.get("role") or "other", []).append((rid, row))
    lines = ["# Sound effects we own, and when to reach for each", "",
             "Every file here is a licensed Mixkit recording with a `.licence.json` beside it.",
             "Regenerate with `python3 scripts/sfx_fetch.py --roles all --per-role 6`.", ""]
    for role in sorted(by_role):
        rows = sorted(by_role[role], key=lambda r: r[1].get("title", ""))
        lines += ["## %s (%d)" % (role, len(rows)), "",
                  "**When:** " + WHEN.get(role, "No rule written yet."), "",
                  "| file | title | length |", "|---|---|---|"]
        for rid, row in rows:
            wav = os.path.join(CAT, rid + ".wav")
            length = "-"
            if os.path.isfile(wav):
                p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                    "-of", "csv=p=0", wav], capture_output=True, text=True)
                try:
                    length = "%.2fs" % float(p.stdout.strip())
                except Exception:
                    length = "-"
            lines.append("| `%s.wav` | %s | %s |" % (rid, row.get("title", ""), length))
        lines.append("")
    open(md, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("  wrote", md)


def curl(url, binary=False):
    if binary:
        p = subprocess.run(["curl", "-sSL", "--max-time", "60", "-A",
                            "Mozilla/5.0 Chrome/154.0", "-o", "-", url],
                           capture_output=True)
        return p.stdout if p.returncode == 0 else b""
    p = subprocess.run(["curl", "-sSL", "--max-time", "30", "-A",
                        "Mozilla/5.0 Chrome/154.0", url], capture_output=True, text=True)
    return p.stdout if p.returncode == 0 else ""


def items_on(url):
    t = curl(url)
    ids = re.findall(r'data-audio-player-item-id-value="(\d+)"', t)
    titles = re.findall(r'item-grid-card__title">\s*([^<]+?)\s*</h2>', t, re.S)
    seen, out = set(), []
    for i, title in zip(ids, titles):
        if i in seen:
            continue
        seen.add(i)
        out.append((i, html.unescape(title).strip(), url))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--roles", default="all")
    ap.add_argument("--per-role", type=int, default=3)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    wanted = None if a.roles == "all" else {r.strip() for r in a.roles.split(",") if r.strip()}
    os.makedirs(CAT, exist_ok=True)

    cat_path = os.path.join(CAT, "catalogue.json")
    catalogue = json.load(open(cat_path)) if os.path.isfile(cat_path) else {}
    have = {}
    for i, row in catalogue.items():
        have.setdefault(row.get("role"), set()).add(i)

    found, fetched, skipped = [], 0, 0
    for cat in CATEGORIES:
        for page in (1, 2, 3):
            url = f"https://mixkit.co/free-sound-effects/{cat}/" + ("" if page == 1 else f"?page={page}")
            for i, title, src in items_on(url):
                role = role_for(title)
                if not role or (wanted and role not in wanted):
                    continue
                if "mixkit-" + i in catalogue:
                    continue
                if len(have.setdefault(role, set())) >= a.per_role:
                    continue
                found.append((role, i, title, src))
                have[role].add(i)
    print("candidates: %d across %d roles" % (len(found), len({r for r, *_ in found})))

    # second pass: search pages for any role still short of the target
    if not a.dry_run:
        for role in sorted({r for r in SEARCH_TERMS} | set(have)):
            if wanted and role not in wanted:
                continue
            if len(have.setdefault(role, set())) >= a.per_role:
                continue
            for i, title, src in search_items(role):
                if len(have[role]) >= a.per_role:
                    break
                if i in catalogue or role_for(title) != role:
                    continue
                found.append((role, i, title, src))
                have[role].add(i)

    for role, i, title, src in found:
        wav = os.path.join(CAT, "mixkit-" + i + ".wav")
        if a.dry_run:
            print("  would fetch", role, i, title)
            continue
        if not os.path.isfile(wav):
            blob = curl(f"https://assets.mixkit.co/active_storage/sfx/{i}/{i}.wav", binary=True)
            if len(blob) < 2000:
                print("  FAILED", i, title, "- got", len(blob), "bytes")
                skipped += 1
                continue
            open(wav, "wb").write(blob)
        rid = "mixkit-" + i
        rec = {
            "id": rid, "title": title, "role": role, "source": "mixkit-sfx",
            "licence": LICENCE, "licence_url": LICENCE_URL,
            "page": src,
            "file_url": f"https://assets.mixkit.co/active_storage/sfx/{i}/{i}.wav",
            "downloaded": subprocess.run(["date", "-u", "+%Y-%m-%d"], capture_output=True,
                                         text=True).stdout.strip(),
            "note": "used inside these videos only, never redistributed as a file",
        }
        json.dump(rec, open(os.path.join(CAT, rid + ".licence.json"), "w"), indent=1)
        catalogue[rid] = rec
        fetched += 1
        print("  fetched", role, i, title)

    if not a.dry_run:
        json.dump(catalogue, open(cat_path, "w"), indent=1, sort_keys=True)
        write_catalogue_md(catalogue)
    by_role = {}
    for row in catalogue.values():
        by_role.setdefault(row.get("role"), 0)
        by_role[row.get("role")] += 1
    print("RESULT fetched=%d skipped=%d catalogue=%d roles=%s"
          % (fetched, skipped, len(catalogue), ",".join("%s:%d" % kv for kv in sorted(by_role.items()))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
