#!/usr/bin/env python3
"""state_lib.py - Telegram-free state, env and schedule helpers.

Usage:
  from state_lib import now_wat, read_json, write_json, env
  from state_lib import load_schedule, load_slots, today_slot_rows, build_digest

Why: the content path must not import bot_lib, which drags the Telegram server,
the button flow and the leads bot into every process. These eight helpers need
none of that; they moved here unchanged.

Exit codes: none, this is a library.
"""
import json, os, re, threading, time
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ENV_PATH = os.path.expanduser("~/.dsh/.env")
WAIT = timezone(timedelta(hours=1))

sec_cache = {}


def read_env_file():
    out = {}
    if not os.path.exists(ENV_PATH):
        return out
    with open(ENV_PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[7:].strip()
            if "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def env(name, create=False):
    if name in sec_cache and not create:
        return sec_cache[name]
    v = os.environ.get(name) or read_env_file().get(name)
    if not v:
        # Some provider keys live in ~/.dsh/.credentials.yaml (refs block) rather
        # than .env. Read them here so a config/models.yaml row just works.
        cred = os.path.expanduser("~/.dsh/.credentials.yaml")
        if os.path.exists(cred):
            try:
                import re as _re
                txt = open(cred, encoding="utf-8").read()
                pat = r'^\s*' + _re.escape(name) + r':\s*"?([^"\n]+)"?\s*$'
                m = _re.search(pat, txt, _re.M)
                if m:
                    v = m.group(1).strip()
            except Exception:
                pass
    if not v and create:
        import secrets
        v = secrets.token_urlsafe(32)
        with open(ENV_PATH, "a", encoding="utf-8") as f:
            f.write(f"\n{name}={v}\n")
        try:
            os.chmod(ENV_PATH, 0o600)
        except OSError:
            pass
    if v:
        sec_cache[name] = v
    return v


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def write_json(path, data):
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = "%s.tmp.%d.%d" % (path, os.getpid(), threading.get_ident())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def now_wat():
    return datetime.now(WAIT)


def load_schedule():
    """Tiny parser for schedule.yaml (fixed two-space layout)."""
    path = os.path.join(ROOT, "schedule.yaml")
    out = {}
    track = slot = sub = None
    for raw in open(path, encoding="utf-8"):
        line = raw.rstrip("\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        key, _, val = line.strip().partition(":")
        val = val.strip()
        if indent == 0:
            track = key
            out.setdefault(track, {})
            slot = sub = None
        elif indent == 2 and track:
            slot = key
            out[track][slot] = {}
            sub = None
        elif indent == 4 and track and slot:
            sub = key
            out[track][slot][sub] = {} if val == "" else val
        elif indent >= 6 and track and slot and sub:
            k2, _, v2 = line.strip().partition(":")
            if isinstance(out[track][slot][sub], dict):
                out[track][slot][sub][k2.strip()] = v2.strip()
    return out


def load_slots():
    def arr(track):
        p = os.path.join(ROOT, "tracks", track + ".yaml")
        for line in open(p, encoding="utf-8"):
            if line.strip().startswith("posting_slots_wat:"):
                return re.findall(r'"([0-9:]+)"', line)
        return []
    return {"personal": arr("personal"), "trixel": arr("trixel")}


def today_slot_rows():
    sched = load_schedule()
    slots = load_slots()
    day = now_wat().strftime("%a")
    rows = []
    for track in ("personal", "trixel"):
        for idx, slot_key in enumerate(("slot_1", "slot_2", "slot_3")):
            s = sched.get(track, {}).get(slot_key, {})
            pillar = s.get("by_weekday", {}).get(day) if s.get("by_weekday") else s.get("pillar", "")
            tm = slots[track][idx] if idx < len(slots[track]) else "?"
            rows.append({"track": track, "slot": str(idx + 1), "time": tm, "pillar": pillar or "?"})
    return rows


def build_digest():
    rows = today_slot_rows()
    d = now_wat().strftime("%a %d %b")
    day = now_wat().strftime("%Y%m%d")
    prep = read_json(os.path.join(ROOT, "runs", day + "-prep", "digest.json"), {}) or {}
    pitches = {}
    for p in prep.get("slots", []) or []:
        pitches[f"{p.get('track')}:{p.get('slot')}"] = (p.get("pitch") or "").strip()
    lines = [f"Today's slots \u00b7 {d} (WAT)"]
    for r in rows:
        tag = "P" if r["track"] == "personal" else "T"
        pitch = pitches.get(r["track"] + ":" + r["slot"])
        head = f"{tag}{r['slot']} {r['time']} {r['pillar']}"
        lines.append(f"{head}\n{pitch}" if pitch else head)
    return "\n".join(lines)
