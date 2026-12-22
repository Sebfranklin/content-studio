#!/usr/bin/env python3
"""bot_lib.py - shared helpers for content bot (env, Telegram API, state, schedule)."""

import hmac, json, os, re, subprocess, sys, time, traceback
import urllib.request, urllib.error
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ENV_PATH = os.path.expanduser("~/.dsh/.env")
WAIT = timezone(timedelta(hours=1))
LOG = os.path.join(ROOT, "state", "bot.log")

sec_cache = {}


# The eight Telegram-free helpers moved to state_lib.py (content path imports them
# there directly). Re-exported so leads_bot.py and any older caller keep working.
from state_lib import (  # noqa: E402,F401
    env, read_json, write_json, now_wat,
    load_schedule, load_slots, today_slot_rows, build_digest,
)


def log(msg):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}\n")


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


def tg(method, payload=None, timeout=30):
    token = env("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN missing")
    req = urllib.request.Request(
        "https://api.telegram.org/bot" + token + "/" + method,
        data=json.dumps(payload or {}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode()[:300]
        except Exception:
            body = ""
        log(f"tg {method} http {e.code} {body}")
        return {"ok": False, "error": body}
    except Exception as e:
        log(f"tg {method} error {str(e)[:200]}")
        return {"ok": False, "error": str(e)[:200]}


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def write_json(path, data):
    import threading as _th
    _dir = os.path.dirname(path)
    if _dir:
        os.makedirs(_dir, exist_ok=True)
    tmp = "%s.tmp.%d.%d" % (path, os.getpid(), _th.get_ident())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)


import threading as _threading
_SESSION_LOCK = _threading.Lock()
SESSION_PATH = os.path.join(ROOT, "state", "active_session.json")
BRIEF_PATH = os.path.join(ROOT, "state", "brief.json")
POLLS_PATH = os.path.join(ROOT, "state", "polls.json")

DEFAULT_SESSION = {
    "track": "personal", "format": "single_card", "visual": "clean_light",
    "slot": "1", "awaiting": "", "run_id": "", "status_msg_id": None,
    "digest_msg_id": None, "updated_at": "",
}


def get_session():
    with _SESSION_LOCK:
        return _get_session_locked()


def _get_session_locked():
    s = read_json(SESSION_PATH, {})
    out = dict(DEFAULT_SESSION)
    out.update(s)
    return out


def save_session(s):
    s["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _SESSION_LOCK:
        write_json(SESSION_PATH, s)


def get_brief():
    with _SESSION_LOCK:
        b = read_json(BRIEF_PATH, {})
    return b if isinstance(b, dict) else {}


def save_brief(b):
    b["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _SESSION_LOCK:
        write_json(BRIEF_PATH, b)


def now_wat():
    return datetime.now(WAIT)


def run_id_default(track):
    return now_wat().strftime("%Y%m%d-%H%M%S") + "-" + (track or "personal")


def ensure_run_dir(session):
    if not session.get("run_id"):
        session["run_id"] = run_id_default(session.get("track", "personal"))
    d = os.path.join(ROOT, "runs", session["run_id"])
    os.makedirs(os.path.join(d, "input"), exist_ok=True)
    return d



TRACK_BTN = [("Personal", "track:personal"), ("Trixel", "track:trixel"), ("This Week Builds", "act:builds")]
FORMAT_BTN = [("Single Card", "fmt:single_card"), ("Carousel", "fmt:carousel"), ("X Thread", "fmt:x_thread"), ("Short Video", "fmt:short_video")]
VISUAL_BTN = [("Clean Light", "vis:clean_light"), ("Dark Amber", "vis:dark_amber"), ("Royal Blue", "vis:royal_blue"), ("Stickman", "vis:stickman"), ("AI Prompt", "vis:ai_prompt"), ("Custom Style", "vis:custom_style")]
ACTION_BTN = [("Push", "act:push"), ("Polls", "act:polls"), ("Skip", "act:skip")]
INPUT_BTN = [("Input Idea", "act:input_idea"), ("Voice Note", "act:voice"), ("Drop Image", "act:drop_image")]


def main_keyboard():
    return {"inline_keyboard": [
        [{"text": "Personal", "callback_data": "w:track:personal"}, {"text": "Trixel", "callback_data": "w:track:trixel"}, {"text": "Builds", "callback_data": "act:builds"}],
        [{"text": "Single Card", "callback_data": "w:fmt:single_card"}, {"text": "Carousel", "callback_data": "w:fmt:carousel"}],
        [{"text": "X Thread", "callback_data": "w:fmt:x_thread"}, {"text": "Short Video", "callback_data": "w:fmt:short_video"}],
        [{"text": "Push", "callback_data": "act:push"}, {"text": "Polls", "callback_data": "act:polls"}, {"text": "Skip", "callback_data": "act:skip"}],
    ]}


def status_text(session, brief):
    idea = (brief.get("idea") or "").strip().replace("\n", " ")
    idea_line = idea[:70] + ("…" if len(idea) > 70 else "") if idea else "none yet"
    lines = [
        f"Content Bot · {session['track']} · slot {session['slot']}",
        f"Format: {session['format']} | Visual: {session['visual']}",
        f"Idea: {idea_line}",
    ]
    if brief.get("custom_style"):
        lines.append(f"Style: {brief['custom_style'][:60]}")
    if brief.get("repo_seed"):
        lines.append(f"Seed repo: {brief['repo_seed']}")
    if brief.get("images"):
        lines.append(f"Images: {len(brief['images'])}")
    if brief.get("polls"):
        lines.append("Polls: " + ", ".join(f"{k}={v}" for k, v in brief["polls"].items()))
    lines.append("Tap a toggle or Push / Polls / Skip.")
    return "\n".join(lines[:8])


def send_status(session, brief, force_new=False, text=None):
    chat = env("TELEGRAM_CHAT_ID")
    body = text or status_text(session, brief)
    kb = main_keyboard()
    mid = session.get("status_msg_id")
    if mid and not force_new:
        r = tg("editMessageText", {"chat_id": chat, "message_id": mid, "text": body, "reply_markup": kb})
        if r.get("ok"):
            return mid
    r = tg("sendMessage", {"chat_id": chat, "text": body, "reply_markup": kb})
    if r.get("ok"):
        mid = r["result"]["message_id"]
        session["status_msg_id"] = mid
        save_session(session)
    return mid


def send_msg(text, kb=None, parse_mode=None):
    chat = env("TELEGRAM_CHAT_ID")
    p = {"chat_id": chat, "text": text[:4000]}
    if kb:
        p["reply_markup"] = kb
    if parse_mode:
        p["parse_mode"] = parse_mode
    r = tg("sendMessage", p)
    return r.get("result", {}).get("message_id") if r.get("ok") else None


def edit_msg(mid, text, kb=None, parse_mode=None):
    chat = env("TELEGRAM_CHAT_ID")
    p = {"chat_id": chat, "message_id": mid, "text": text[:4000]}
    if kb:
        p["reply_markup"] = kb
    if parse_mode:
        p["parse_mode"] = parse_mode
    return tg("editMessageText", p)


def clear_panel(session, keep_mid=None):
    """Remove inline buttons from the previous panel so only the newest card is live."""
    old = session.get("last_panel_msg_id")
    if old and str(old) != str(keep_mid):
        tg("editMessageReplyMarkup", {"chat_id": env("TELEGRAM_CHAT_ID"), "message_id": old,
                                      "reply_markup": {"inline_keyboard": []}})
    if keep_mid:
        session["last_panel_msg_id"] = keep_mid
        save_session(session)


def tg_multipart(method, fields, files, timeout=90):
    """Send multipart/form-data to Telegram. files = [(field, path, mime)]."""
    token = env("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN missing")
    import uuid
    boundary = "----contentbot" + uuid.uuid4().hex
    parts = []
    for k, v in (fields or {}).items():
        val = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
        parts.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{val}\r\n").encode())
    for field, path, mime in files:
        filename = os.path.basename(path)
        with open(path, "rb") as f:
            data = f.read()
        head = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{filename}\"\r\n"
                f"Content-Type: {mime}\r\n\r\n").encode()
        parts.append(head + data + b"\r\n")
    parts.append((f"--{boundary}--\r\n").encode())
    body = b"".join(parts)
    req = urllib.request.Request(
        "https://api.telegram.org/bot" + token + "/" + method,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            msg = e.read().decode()[:200]
        except Exception:
            msg = ""
        log(f"tg multipart {method} http {e.code} {msg}")
        return {"ok": False, "error": msg}
    except Exception as e:
        log(f"tg multipart {method} error {str(e)[:160]}")
        return {"ok": False, "error": str(e)[:160]}


def send_document(path, caption="", mime="text/csv"):
    """Send one local file as a Telegram document to the owner chat."""
    if not os.path.isfile(path):
        return {"ok": False, "error": "file not found"}
    fields = {"chat_id": env("TELEGRAM_CHAT_ID")}
    if caption:
        fields["caption"] = caption[:1024]
    return tg_multipart("sendDocument", fields, [("document", path, mime)])


def download_telegram_file(file_id, dest, max_bytes=25 * 1024 * 1024):
    token = env("TELEGRAM_BOT_TOKEN")
    r = tg("getFile", {"file_id": file_id})
    if not r.get("ok"):
        raise RuntimeError("getFile failed")
    fpath = r["result"]["file_path"]
    uri = "https://api.telegram.org/file/bot" + token + "/" + fpath
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with urllib.request.urlopen(uri, timeout=60) as resp:
        data = resp.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise RuntimeError("file too large")
    with open(dest, "wb") as f:
        f.write(data)
    return len(data)


def transcribe_assemblyai(audio_path):
    key = env("ASSEMBLYAI_API_KEY")
    if not key:
        return None, "ASSEMBLYAI_API_KEY missing — voice note saved, transcript skipped."
    with open(audio_path, "rb") as f:
        audio = f.read()
    headers = {"authorization": key}
    req = urllib.request.Request("https://api.assemblyai.com/v2/upload", data=audio,
                                 headers={**headers, "content-type": "application/octet-stream"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        upload_url = json.loads(r.read().decode())["upload_url"]
    body = json.dumps({"audio_url": upload_url}).encode()
    req = urllib.request.Request("https://api.assemblyai.com/v2/transcript", data=body,
                                 headers={**headers, "content-type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        tid = json.loads(r.read().decode())["id"]
    deadline = time.time() + 90
    while time.time() < deadline:
        req = urllib.request.Request("https://api.assemblyai.com/v2/transcript/" + tid, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.loads(r.read().decode())
        if d.get("status") == "completed":
            return d.get("text", ""), None
        if d.get("status") == "error":
            return None, "transcription error: " + str(d.get("error", ""))[:150]
        time.sleep(2)
    return None, "transcription timed out; try a shorter note."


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
        val = val.strip().strip('"')
        if indent == 0:
            track = key
            out.setdefault(track, {})
            slot = sub = None
        elif indent == 2 and key.startswith("slot_"):
            slot = key
            out[track][slot] = {"by_weekday": {}}
            sub = None
        elif indent == 4 and slot:
            if key == "by_weekday":
                sub = "by_weekday"
            else:
                out[track][slot][key] = val
                sub = None
        elif indent == 6 and slot and sub == "by_weekday":
            out[track][slot]["by_weekday"][key] = val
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
    lines = [f"Today's slots · {d} (WAT)"]
    kb = []
    for r in rows:
        tag = "P" if r["track"] == "personal" else "T"
        pitch = pitches.get(r["track"] + ":" + r["slot"])
        line = f"{tag} {r['time']} · {r['pillar']}"
        if pitch:
            line += " — " + pitch[:95]
        lines.append(line)
    for r in rows:
        tag = "P" if r["track"] == "personal" else "T"
        base = f"d:{r['track']}:{r['slot']}"
        kb.append([
            {"text": f"{tag}{r['slot']} Draft", "callback_data": base + ":draft"},
            {"text": f"{tag}{r['slot']} Swap", "callback_data": base + ":swap"},
            {"text": f"{tag}{r['slot']} Skip", "callback_data": base + ":skip"},
        ])
    return "\n".join(lines[:8]), {"inline_keyboard": kb}


def handle_start(session, brief):
    session["awaiting"] = ""
    # Deprecated content button flow removed: never import ui/flow here.
    send_status(session, brief, force_new=True)


def handle_text(text, session, brief):
    text = text.strip()
    if text in ("/start", "/menu"):
        return handle_start(session, brief)
    if text == "/stickman":
        session["awaiting"] = "stickman"
        save_session(session)
        send_msg("Send the stickman image now (as a photo) and I will save it as assets/personal/stickman-ref.png.")
        return
    if session.get("awaiting") == "custom_style":
        brief["custom_style"] = text[:200]
        brief["color_mood"] = "custom"
        session["color_mood"] = "custom"
        session["awaiting"] = ""
        save_brief(brief); save_session(session)
        send_status(session, brief)
        return
    if session.get("awaiting") == "alter":
        brief.setdefault("alters", []).append(text[:300])
        session["awaiting"] = ""
        save_brief(brief); save_session(session)
        send_msg("Alter note saved for this slot.")
        return
    # Any plain text is captured as the idea (also covers Input Idea flow)
    brief["idea"] = text[:2000]
    session["awaiting"] = ""
    save_brief(brief); save_session(session)
    send_status(session, brief, text="Idea saved.\n" + status_text(session, brief))


def handle_photo(msg, session, brief):
    photos = msg.get("photo") or []
    if not photos:
        return
    file_id = photos[-1]["file_id"]
    if session.get("awaiting") == "stickman":
        dest = os.path.join(ROOT, "assets", "personal", "stickman-ref.png")
        download_telegram_file(file_id, dest)
        ypath = os.path.join(ROOT, "tracks", "personal.yaml")
        y = open(ypath, encoding="utf-8").read()
        y = re.sub(r"enabled:\s*false", "enabled: true", y)
        open(ypath, "w", encoding="utf-8").write(y)
        session["awaiting"] = ""
        save_session(session)
        send_msg("Stickman reference updated at assets/personal/stickman-ref.png (stickman_ref enabled).")
        return
    rdir = ensure_run_dir(session)
    dest = os.path.join(rdir, "input", f"photo-{int(time.time())}.jpg")
    download_telegram_file(file_id, dest)
    rel = os.path.relpath(dest, ROOT)
    was_image = session.get("awaiting") == "image"
    brief.setdefault("images", []).append(rel)
    save_brief(brief); save_session(session)
    send_msg(f"Image saved ({rel}). Brief now has {len(brief['images'])} image(s).")
    if was_image:
        session["awaiting"] = ""
        save_session(session)
        send_status(session, brief)
    else:
        send_status(session, brief)


def handle_voice(msg, session, brief):
    voice = msg.get("voice") or msg.get("audio")
    if not voice:
        return
    rdir = ensure_run_dir(session)
    dest = os.path.join(rdir, "voice.ogg")
    download_telegram_file(voice["file_id"], dest)
    send_msg("Voice note saved. Transcribing…")
    try:
        text, err = transcribe_assemblyai(dest)
    except Exception as e:
        text, err = None, "transcription failed: " + str(e)[:120]
    if text:
        old_idea = (brief.get("idea") or "").strip()
        if old_idea and old_idea != text.strip() and session.get("run_id"):
            session["run_id"] = ""
        brief["idea"] = text[:2000]
        brief["voice_path"] = os.path.relpath(dest, ROOT)
        save_brief(brief); save_session(session)
        send_status(session, brief, text="Transcript saved as idea.\n" + status_text(session, brief))
    else:
        send_msg((err or "transcription unavailable") + f"\nAudio at {os.path.relpath(dest, ROOT)}")


