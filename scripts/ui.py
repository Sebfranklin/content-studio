#!/usr/bin/env python3
# DEPRECATED 2026-12-21: old content button flow; not imported by the live path.
"""ui.py - compact native Telegram wizard UI (HTML, horizontal buttons, one live panel)."""
import html as _html
import os as _os
import sys as _sys
if True:  # dormant legacy flow: never run, even as __main__ (it sends to the formal chat)
    raise ImportError("legacy content flow is disabled: live doors are studio.py + content_bot.py")
import os, shutil, subprocess, urllib.request
from bot_lib import *  # noqa: F401,F403


def esc(s):
    return _html.escape(str(s or ""))


def _btn(text, data):
    return {"text": text, "callback_data": data}


def _rows(pairs):
    # every row must carry 2-3 buttons (never a lone button)
    out = []
    for row in pairs:
        items = [_btn(t, d) for t, d in row]
        if len(items) == 1:
            items.append(_btn("Menu", "w:menu"))
        out.append(items)
    return {"inline_keyboard": out}


def _edit_or_send(session, text, kb=None, force_new=False):
    mid = session.get("status_msg_id")
    if mid and not force_new:
        r = edit_msg(mid, text, kb, parse_mode="HTML")
        if r.get("ok"):
            session["last_panel_msg_id"] = mid
            save_session(session)
            return mid
    payload = {"chat_id": env("TELEGRAM_CHAT_ID"), "text": text[:4000], "parse_mode": "HTML"}
    if kb:
        payload["reply_markup"] = kb
    r = tg("sendMessage", payload)
    if r.get("ok"):
        new_mid = r["result"]["message_id"]
        clear_panel(session, new_mid)  # strip buttons from previous card
        session["status_msg_id"] = new_mid
        session["last_panel_msg_id"] = new_mid
        save_session(session)
        return new_mid
    return None


def _summary(session, brief):
    idea = (brief.get("idea") or "").strip().replace("\n", " ")
    idea = (idea[:52] + "…") if len(idea) > 52 else (idea or "none yet")
    return (f"{session.get('track','personal').title()} · {str(session.get('format','single_card')).replace('_',' ')}"
            f" · {str(session.get('visual','pure_html')).replace('_',' ')}"
            f"\nSlides: {esc(brief.get('slide_count') or 'Auto')} · Mood: {esc(brief.get('color_mood') or 'Auto')} · Model: {esc(session.get('model_tier') or brief.get('model_tier') or 'asap')}"
            f"\nIdea: <i>{esc(idea)}</i>")


NATIVE_MENU_ROWS = [
    [("New Post", "New Post"), ("Draft", "Draft"), ("Approve", "Approve")],
    [("Chat", "Chat"), ("Digest", "Digest"), ("This Week", "This Week")],
    [("Status", "Status"), ("Box", "Box"), ("Stickman", "Stickman")],
    [("Menu", "Menu"), ("Cancel", "Cancel")],
]


def native_menu_markup():
    return {"keyboard": [[{"text": t} for t, _ in row] for row in NATIVE_MENU_ROWS],
            "resize_keyboard": True, "is_persistent": True}


def _send_native_menu(session, text):
    r = tg("sendMessage", {"chat_id": env("TELEGRAM_CHAT_ID"), "text": text[:4000],
                           "parse_mode": "HTML", "reply_markup": native_menu_markup()})
    if r.get("ok"):
        mid = r["result"]["message_id"]
        clear_panel(session, None)
        # The native menu message cannot be edited into an inline panel;
        # keep it only as the menu and let the next panel be a fresh message.
        session["status_msg_id"] = None
        session["last_panel_msg_id"] = None
        save_session(session)
        return mid
    return None


def show_menu(session, brief, note=""):
    session["stage"] = "menu"; session["awaiting"] = ""
    save_session(session)
    text = "<b>Content Studio</b>\n" + _summary(session, brief)
    if session.get("run_id"):
        draft_ready = os.path.isfile(os.path.join(ROOT, "runs", session["run_id"], "04_draft.json"))
        if draft_ready:
            text += "\nDraft ready — tap Draft to review, or Approve to render."
    if note:
        text += f"\n{esc(note)}"
    return _send_native_menu(session, text)


def start_new(session, brief):
    session["stage"] = "wizard"; session["awaiting"] = ""; session["run_id"] = ""; session["slot"] = "1"
    save_session(session)
    return step1(session, brief)


def step1(session, brief, note=""):
    text = "<b>Step 1 of 6 · Track</b>\nWho is this post for?" + (f"\n{esc(note)}" if note else "")
    kb = _rows([[("Personal", "w:track:personal"), ("Trixel", "w:track:trixel")],
                [("Menu", "w:menu"), ("Cancel", "w:cancel")]])
    return _edit_or_send(session, text, kb)


def step2(session, brief):
    text = f"<b>Step 2 of 6 · Format</b>\nTrack: {esc(session.get('track','personal').title())}\nHow should it be made?"
    kb = _rows([
        [("Single Card", "w:fmt:single_card"), ("Carousel", "w:fmt:carousel")],
        [("X Thread", "w:fmt:x_thread"), ("Short Video", "w:fmt:short_video")],
        [("Back", "w:back:1"), ("Cancel", "w:cancel")],
    ])
    return _edit_or_send(session, text, kb)


def step3(session, brief):
    text = "<b>Step 3 of 6 · Slide Count</b>\nHow many slides? Auto lets the story decide."
    kb = _rows([
        [("Auto", "w:count:auto"), ("1", "w:count:1"), ("4", "w:count:4")],
        [("6", "w:count:6"), ("8+", "w:count:8+")],
        [("Back", "w:back:2"), ("Cancel", "w:cancel")],
    ])
    return _edit_or_send(session, text, kb)


def step4(session, brief):
    text = "<b>Step 4 of 6 · Color / Mood</b>\nAuto matches the topic emotion. Custom takes your own color/style line."
    kb = _rows([
        [("Auto Match", "w:mood:auto"), ("Light", "w:mood:light"), ("Dark", "w:mood:dark")],
        [("Royal Touch", "w:mood:royal_touch"), ("Custom", "w:mood:custom")],
        [("Back", "w:back:3"), ("Cancel", "w:cancel")],
    ])
    return _edit_or_send(session, text, kb)


def step5(session, brief, note=""):
    text = "<b>Step 5 of 6 · Visual</b>\nPure HTML+SVG is bespoke AI art. Stickman blends the ref seamlessly." + (f"\n{esc(note)}" if note else "")
    kb = _rows([
        [("HTML+SVG", "w:vis:pure_html"), ("Stickman", "w:vis:stickman")],
        [("Drop Photo", "w:vis:drop_photo"), ("AI Prompt", "w:vis:ai_art_prompt")],
        [("Back", "w:back:4"), ("Cancel", "w:cancel")],
    ])
    return _edit_or_send(session, text, kb)


def step6(session, brief, note=""):
    session["awaiting"] = ""; save_session(session)
    text = "<b>Step 6 of 6 · Idea & Push</b>\n" + _summary(session, brief)
    if note:
        text += f"\n{esc(note)}"
    cur = session.get("model_tier") or brief.get("model_tier") or "asap"
    mbtn = lambda t, lbl: (lbl + (" ✓" if cur == t else ""), "w:tier:" + t)
    kb = _rows([
        [("Input Idea", "act:input_idea"), ("Voice Note", "act:voice")],
        [("Drop Image", "act:drop_image"), ("Polls", "act:polls")],
        [("Push", "act:push"), ("Skip", "act:skip")],
        [mbtn("asap", "Asap"), mbtn("balanced", "Balanced"), mbtn("flex", "Flex")],
        [("Back", "w:back:5"), ("Cancel", "w:cancel")],
    ])
    return _edit_or_send(session, text, kb)


def show_status(session, brief, count_runs=True):
    runs_dir = os.path.join(ROOT, "runs")
    n_runs = len([d for d in os.listdir(runs_dir) if os.path.isdir(os.path.join(runs_dir, d))]) if os.path.isdir(runs_dir) and count_runs else 0
    text = ("<b>Status</b>\n" + _summary(session, brief) +
            f"\nStage: {esc(session.get('stage','menu'))} · waiting: {esc(session.get('awaiting') or 'none')}" +
            f"\nRun: <code>{esc(session.get('run_id') or 'none')}</code> · runs saved: {n_runs}")
    kb = _rows([[("New Post", "w:new"), ("Box", "w:box"), ("Menu", "w:menu")]])
    return _edit_or_send(session, text, kb, force_new=True)


def cancel_flow(session, brief):
    session.update({"stage": "menu", "awaiting": "", "run_id": "", "chat_mode": False})
    save_session(session)
    return show_menu(session, brief, note="Flow cancelled.")


def open_chat(session, brief):
    session["awaiting"] = "chat"; session["chat_mode"] = True; session["stage"] = "chat"
    save_session(session)
    text = "<b>Chat mode</b>\nTalk freely — I can see your active run, recent history and builds.\nUse /new for the structured post flow."
    kb = _rows([[("New Post", "w:new"), ("Menu", "w:menu")]])
    return _edit_or_send(session, text, kb)


def _free_gb(path):
    try:
        st = os.statvfs(path)
        return round(st.f_bavail * st.f_frsize / (1024 ** 3), 2)
    except Exception:
        return -1


def _active(svc):
    try:
        p = subprocess.run(["systemctl", "--user", "is-active", svc], capture_output=True, text=True, timeout=5)
        return p.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def box_status_text():
    uptime_s = 0
    try:
        uptime_s = float(open("/proc/uptime").read().split()[0])
    except Exception:
        pass
    up_h = int(uptime_s // 3600); up_m = int((uptime_s % 3600) // 60)
    # health checks
    def _ok(url, timeout=3):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as r:
                return 200 <= r.status < 300
        except Exception:
            return False
    bot_ok = _ok("http://127.0.0.1:4321/health")
    sail_ok = _ok("http://127.0.0.1:4141/v1/models", 4)
    svc_bot = _active("content-bot.service")
    svc_sail = _active("sail-proxy.service")
    # next slots
    try:
        slots = load_slots()
        now = now_wat()
        upcoming = []
        for track, arr in slots.items():
            for tm in arr:
                hh, mm = map(int, tm.split(":"))
                t = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
                if t <= now:
                    from datetime import timedelta
                    t += timedelta(days=1)
                upcoming.append((t, track, tm))
        upcoming.sort()
        nxt = ", ".join(f"{tr[0].upper()} {tm} {t.strftime('%H:%M')}" for t, tr, tm in upcoming[:3])
    except Exception:
        nxt = "unknown"
    lines = [
        "<b>Box Status</b>",
        f"Uptime: {up_h}h {up_m}m · /data free: {_free_gb('/data')}G · /tmp free: {_free_gb('/tmp')}G",
        f"content-bot: {svc_bot} · health: {'ok' if bot_ok else 'FAIL'}",
        f"sail-proxy: {svc_sail} · models: {'ok' if sail_ok else 'FAIL'}",
        f"Next slots (WAT): {nxt}",
        "InstaBox: CLI has no sleep command; auto-pauses after 30 idle min and wakes on any Telegram message.",
    ]
    return "\n".join(lines)


def show_box(session, brief, note=""):
    text = "<b>Box Status</b>\n" + box_status_text().split("\n", 1)[1]
    if note:
        text += f"\n{esc(note)}"
    kb = _rows([
        [("Refresh", "box:refresh"), ("Clean tmp", "box:clean")],
        [("Restart Bot", "box:restart"), ("Check Pause/Sleep", "box:sleep")],
        [("Menu", "w:menu"), ("Cancel", "w:cancel")],
    ])
    return _edit_or_send(session, text, kb, force_new=True)


def _clean_tmp():
    # This module is disabled at import (raises ImportError above), so nothing
    # here runs; the path is computed from __file__ rather than ROOT because the
    # star import that defines ROOT is below the guard. Two dirname()s from
    # scripts/ui.py are this repo's root; tmp/ is created there by the render
    # scripts, so on a fresh checkout this is a missing directory and frees 0.
    tmp = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tmp")
    freed = 0
    removed = []
    if os.path.isdir(tmp):
        for name in os.listdir(tmp):
            p = os.path.join(tmp, name)
            if not os.path.isdir(p) or name == "chrome-profile":
                continue
            # only content scratch dirs (never search.db or user files)
            if not (any(ch.isdigit() for ch in name) or name.startswith(("smoke", "phase", "test", "chrome-tmp", "preview"))):
                continue
            try:
                sz = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(p) for f in fs)
                shutil.rmtree(p, ignore_errors=True)
                freed += sz
                removed.append(name)
            except Exception:
                pass
    return len(removed), round(freed / (1024 * 1024), 1)


def handle_box_callback(data):
    if data == "box:refresh":
        return "refresh"
    if data == "box:clean":
        return "clean"
    if data == "box:restart":
        return "restart"
    if data == "box:sleep":
        return "sleep"
    return None


def handle_callback(data, session, brief):
    if data == "w:new":
        start_new(session, brief); return True
    if data == "w:menu":
        show_menu(session, brief); return True
    if data == "w:chat":
        open_chat(session, brief); return True
    if data == "w:status":
        show_status(session, brief); return True
    if data == "w:box":
        show_box(session, brief); return True
    if data == "w:cancel":
        cancel_flow(session, brief); return True
    if data == "w:stickman":
        session["awaiting"] = "stickman"; save_session(session)
        send_msg("Send the stickman image now (as a photo).")
        return True
    if data.startswith("w:track:") or data.startswith("track:"):
        tr = data.split(":", 1)[1] if data.startswith("track:") else data.split(":")[-1]
        session["track"] = tr; brief["track"] = tr
        save_brief(brief); save_session(session)
        step2(session, brief); return True
    if data.startswith("w:fmt:") or data.startswith("fmt:"):
        fmt = data.split(":", 1)[1] if data.startswith("fmt:") else data.split(":")[-1]
        session["format"] = fmt; brief["format"] = fmt; save_brief(brief); save_session(session)
        step3(session, brief); return True
    if data.startswith("w:tier:"):
        t = data.split(":", 1)[1]
        session["model_tier"] = t; brief["model_tier"] = t
        save_brief(brief); save_session(session)
        step6(session, brief, note="Model set to " + t + "."); return True
    if data.startswith("w:count:"):
        val = data.split(":", 1)[1]
        session["slide_count"] = val; brief["slide_count"] = val
        save_brief(brief); save_session(session)
        step4(session, brief); return True
    if data == "w:mood:custom":
        session["awaiting"] = "custom_style"; save_session(session)
        _edit_or_send(session, "<b>Step 4 of 6 · Custom Color / Mood</b>\nSend one short color/style line.", _rows([[("Menu", "w:menu"), ("Cancel", "w:cancel")]]))
        return True
    if data.startswith("w:mood:"):
        val = data.split(":", 1)[1]
        session["color_mood"] = val; brief["color_mood"] = val
        save_brief(brief); save_session(session)
        step5(session, brief); return True
    if data.startswith("w:vis:"):
        v = data.split(":", 1)[1]
        session["visual"] = v; brief["visual"] = v
        save_brief(brief); save_session(session)
        step6(session, brief); return True
    # legacy vis callbacks
    if data.startswith("vis:"):
        v = data.split(":", 1)[1]
        legacy = {"clean_light": ("light", "pure_html"), "dark_amber": ("dark", "pure_html"),
                  "royal_blue": ("royal_touch", "pure_html"), "stickman": ("auto", "stickman"),
                  "ai_art_prompt": ("auto", "ai_art_prompt"), "custom_style": ("custom", "pure_html")}
        mood, vis = legacy.get(v, ("auto", "pure_html"))
        if v == "custom_style":
            session["awaiting"] = "custom_style"; save_session(session)
            _edit_or_send(session, "<b>Step 4 of 6 · Custom Color / Mood</b>\nSend one short color/style line.", _rows([[("Menu", "w:menu"), ("Cancel", "w:cancel")]]))
            return True
        session["color_mood"] = mood; brief["color_mood"] = mood
        session["visual"] = vis; brief["visual"] = vis
        save_brief(brief); save_session(session)
        step6(session, brief); return True
    if data.startswith("w:back:"):
        n = data.split(":")[-1]
        {"1": step1, "2": step2, "3": step3, "4": step4, "5": step5}.get(n, step6)(session, brief)
        return True
    return False
