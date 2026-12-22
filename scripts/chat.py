#!/usr/bin/env python3
# DEPRECATED 2026-12-21: old content button flow; not imported by the live path.
"""chat.py - free-form Telegram agent chat on Sail asap/balanced (read-only context)."""
import json, os, re, subprocess, sys
import os as _os
import sys as _sys
if True:  # dormant legacy flow: never run, even as __main__ (it sends to the formal chat)
    raise ImportError("legacy content flow is disabled: live doors are studio.py + content_bot.py")
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
CHAT_LOG = os.path.join(ROOT, "state", "chat_history.jsonl")
MAX_MESSAGES = 24  # rolling 12 turns

CHAT_SYSTEM = """You are Franklin's content studio assistant in Telegram. Reply briefly, friendly and human: 2-5 short lines, plain English, no hype, no emoji spam, never mention being an AI. You can read the active run, draft preview, recent history, the real local Trixel service catalog/prices and weekly build summary. You cannot edit files directly, but the structured flow can: to approve an active draft tap Approve (or Draft then Approve), or type Approve; to change it tap Alter or type Alter. Never tell the user there is no Approve button: the menu has Draft and Approve, and the draft card has Approve / Alter / Swap Hook / Skip. Use the supplied context only; if something is missing, say exactly what is missing. Never invent prices or services; use the catalog/index when supplied. When asked what Trixel offers, list several real services WITH their Naira prices from the supplied index. Never say you cannot browse the VM/local files: the catalog index and weekly build scan are supplied in context."""


def _read_history():
    out = []
    if os.path.exists(CHAT_LOG):
        for line in open(CHAT_LOG, encoding="utf-8"):
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out


def _append(role, text):
    rows = _read_history()
    rows.append({"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "role": role, "text": text[:2000]})
    rows = rows[-MAX_MESSAGES:]
    os.makedirs(os.path.dirname(CHAT_LOG), exist_ok=True)
    with open(CHAT_LOG, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def _active_context(session, brief):
    rid = session.get("run_id") or ""
    ctx = {"active": {"track": session.get("track"), "format": session.get("format"),
                     "visual": session.get("visual"), "stage": session.get("stage")},
           "brief": {k: brief.get(k) for k in ("track", "format", "visual", "custom_style", "idea", "repo_seed") if brief.get(k)},
           "run_id": rid}
    if rid:
        rdir = os.path.join(ROOT, "runs", rid)
        d = None
        try:
            wrap = json.load(open(os.path.join(rdir, "04_draft.json"), encoding="utf-8"))
            d = wrap.get("draft", wrap)
        except Exception:
            pass
        if d:
            ctx["draft_summary"] = {k: d.get(k) for k in ("format", "hook", "tweets", "slides", "caption", "script") if d.get(k) is not None}
            if isinstance(ctx["draft_summary"].get("slides"), list):
                ctx["draft_summary"]["slides"] = ctx["draft_summary"]["slides"][:6]
            if isinstance(ctx["draft_summary"].get("script"), str):
                ctx["draft_summary"]["script"] = ctx["draft_summary"]["script"][:600]
            ctx["draft_summary"] = json.dumps(ctx["draft_summary"], ensure_ascii=False)[:1800]
        hooks = None
        try:
            hooks = json.load(open(os.path.join(rdir, "03_hooks.json"), encoding="utf-8"))
            ctx["hooks"] = [{"hook": h.get("hook"), "why": h.get("why")} for h in (hooks.get("hooks") or [])[:3]]
        except Exception:
            pass
    return ctx


def _recent_history():
    rows = []
    for track in ("personal", "trixel"):
        p = os.path.join(ROOT, "state", track, "history.jsonl")
        if os.path.exists(p):
            for line in open(p, encoding="utf-8"):
                try:
                    r = json.loads(line)
                    rows.append((r.get("date", ""), track, r.get("status"), (r.get("hook") or r.get("angle") or "")[:100]))
                except Exception:
                    pass
    rows.sort(reverse=True)
    return [{"date": d[:10], "track": t, "status": s, "hook": h} for d, t, s, h in rows[:6]]


def _trixel_index():
    try:
        p = subprocess.run([sys.executable, os.path.join(HERE, "trixel_lookup.py"), "--index"], capture_output=True, text=True, timeout=20)
        d = json.loads(p.stdout)
        return d if isinstance(d, list) else []
    except Exception:
        return []


def _catalog_if_relevant(text):
    low = text.lower()
    if not re.search(r"price|cost|packag|quote|naira|₦|website|store|bot|booking|logo|flyer|seo|maintenance|scope|whatsapp|trixel|service|include|exclude|landing|redesign|migration|telegram|e-commerce|ecommerce", low):
        return None
    out = {"services_index": _trixel_index()}
    try:
        arg = re.sub(r"[^a-zA-Z0-9 ]+", " ", text).strip()[:80]
        p = subprocess.run([sys.executable, os.path.join(HERE, "trixel_lookup.py"), arg], capture_output=True, text=True, timeout=20)
        d = json.loads(p.stdout)
        if d.get("ok") and d.get("service"):
            out["matched_service"] = d.get("service")
            out["also_considered_index"] = d.get("also_considered_index")
        else:
            out["note"] = "no exact service match; use services_index"
    except Exception:
        pass
    return out


def _builds_if_relevant(text):
    if not re.search(r"build|built|ship|shipped|this week|commit|repo|week", text.lower()):
        return None
    try:
        p = subprocess.run([sys.executable, os.path.join(HERE, "scan_builds.py"), "--days", "7"], capture_output=True, text=True, timeout=40)
        d = json.loads(p.stdout)
        return {"total_commits": d.get("total_commits"),
                "repos": [{"repo": r["repo"], "count": r["count"], "latest": [c["subject"][:80] for c in r["commits"][:3]]} for r in d.get("repos", [])[:6]]}
    except Exception:
        return None


def handle_chat(text, session=None, brief=None):
    try:
        import writer
    except Exception as e:
        return "Chat is unavailable right now: " + str(e)[:100]
    session = session or {}
    brief = brief or {}
    hist = _read_history()[-MAX_MESSAGES:]
    ctx = _active_context(session, brief)
    ctx["recent_history"] = _recent_history()
    cat = _catalog_if_relevant(text)
    if cat:
        ctx["catalog"] = cat
    builds = _builds_if_relevant(text)
    if builds:
        ctx["builds_this_week"] = builds
    turns = [f"{r.get('role')}: {r.get('text')}" for r in hist[-12:]]
    tail = {"context": ctx, "recent_chat": turns, "user_message": text[:1200]}
    try:
        content, usage = writer.call_sail(CHAT_SYSTEM, json.dumps(tail, ensure_ascii=False),
                                          tier="asap", mode="chat", run_id=session.get("run_id", ""), max_tokens=450)
    except Exception as e:
        return "I couldn't reach the chat model just now. Try again in a moment. (" + str(e)[:80] + ")"
    reply = (content or "").strip()
    if not reply:
        reply = "I'm here — tell me what you're working on, or use /new to start a post."
    _append("user", text)
    _append("assistant", reply)
    return reply
