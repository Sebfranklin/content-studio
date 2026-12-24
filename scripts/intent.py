#!/usr/bin/env python3
# DEPRECATED 2026-12-21: old content button flow; not imported by the live path.
"""intent.py - typed-input-wins router so buttons never trap the user."""
import html, json, os, re, subprocess, sys
import os as _os
import sys as _sys
if True:  # dormant legacy flow: never run, even as __main__ (it sends to the formal chat)
    raise ImportError("legacy content flow is disabled: live doors are studio.py + content_bot.py")
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from bot_lib import *  # noqa: F401,F403
import writer, chat, flow, ui

INTENT_SYSTEM = """You are the intent router for Franklin's Telegram content bot. The user typed text instead of tapping buttons. Decide how to handle it and return ONLY valid JSON:
{"mode":"answer_current|partial_pipeline|custom_task","action":"english action name","params":{},"confirmation":"one short line saying what you ran"}
Modes:
- answer_current: apply the typed text to the current step (e.g. custom colour/mood, hook tweak, extra angle, different slide count, change format/track/visual/idea/note). Put any changed fields in params: track, format, slide_count, color_mood, visual, custom_style, idea, note.
- partial_pipeline: run ONLY the steps requested, using one of these actions:
  * research_only (params: topic; text asks Exa/Monid research and stop)
  * hooks_only (params: count, note, topic)
  * design_only (params: copy, slide_count, color_mood, visual, format, idea)
  * trixel_lookup (params: query)
  * scan_builds
  * qa_check
  * pricing_reply (params: query) — lookup Trixel catalog then write reply
  * trixel_index — return the real Trixel catalog list with Naira prices
  * trixel_next_post — pick least recently posted Trixel service and create a brand-new trixel run + hooks/draft
- custom_task: anything outside the normal flow; action "chat"; answer directly using brand voice and tools when useful.
Rules: preserve active run unless text says cancel/new. Typed input always wins; never tell the user to tap a button. Keep confirmation one crisp line. Prefer partial_pipeline for explicit tool requests ("just research...", "skip research and design...", "just give me 5 hooks", "check Trixel pricing and write 1 reply")."""

TRACK_VIS = {"clean_light": ("light", "pure_html"), "dark_amber": ("dark", "pure_html"),
             "royal_blue": ("royal_touch", "pure_html"), "stickman": ("auto", "stickman"),
             "ai_art_prompt": ("auto", "ai_art_prompt"), "custom_style": ("custom", "pure_html")}


def _next_kb():
    return {"inline_keyboard": [
        [{"text": "New Post", "callback_data": "w:new"}, {"text": "Menu", "callback_data": "w:menu"}, {"text": "Chat", "callback_data": "w:chat"}],
    ]}


def _apply_params(session, brief, params):
    if not isinstance(params, dict):
        return
    old_idea = (brief.get("idea") or "").strip()
    new_idea = (params.get("idea") or "").strip()
    if new_idea and old_idea and new_idea != old_idea and session.get("run_id"):
        session["run_id"] = ""
        write_json(os.path.join(ROOT, "runs"), {}) if False else None
    for k in ("track", "format", "slide_count", "color_mood", "visual", "custom_style", "idea"):
        if params.get(k) not in (None, ""):
            session[k] = params[k]
            brief[k] = params[k]
    if params.get("note"):
        brief["typed_note"] = str(params["note"])[:500]
        brief.setdefault("alters", []).append(str(params["note"])[:300])
    # normalize/validate mood + visual values
    moods = {"auto", "light", "dark", "royal_touch", "custom"}
    raw_mood = str(session.get("color_mood") or brief.get("color_mood") or "auto")
    if raw_mood not in moods:
        brief["custom_style"] = brief.get("custom_style") or raw_mood[:200]
        session["color_mood"] = brief["color_mood"] = "custom"
    vis_ok = {"pure_html", "stickman", "drop_photo", "ai_art_prompt"}
    raw_vis = session.get("visual")
    if raw_vis and raw_vis not in vis_ok and raw_vis not in TRACK_VIS:
        session["visual"] = brief["visual"] = "pure_html"
    # normalize legacy visual values
    v = session.get("visual")
    if v in TRACK_VIS:
        mood, vis = TRACK_VIS[v]
        if v not in ("stickman", "ai_art_prompt"):
            session["color_mood"] = mood; brief["color_mood"] = mood
        session["visual"] = vis; brief["visual"] = vis
    save_brief(brief); save_session(session)


def _panel(session, text, kb=None, htmlmode=False):
    p = {"chat_id": env("TELEGRAM_CHAT_ID"), "text": text[:3800]}
    if kb:
        p["reply_markup"] = kb
    if htmlmode:
        p["parse_mode"] = "HTML"
    r = tg("sendMessage", p)
    if r.get("ok"):
        mid = r["result"]["message_id"]
        clear_panel(session, mid)
        session["status_msg_id"] = mid
        session["last_panel_msg_id"] = mid
        save_session(session)
        return mid
    return None


def _ensure_run(session, brief):
    rid = session.get("run_id") or flow.run_id_default(session.get("track", "personal"))
    session["run_id"] = rid
    rdir = os.path.join(ROOT, "runs", rid)
    os.makedirs(os.path.join(rdir, "input"), exist_ok=True)
    brief["track"] = brief.get("track") or session.get("track", "personal")
    brief["format"] = brief.get("format") or session.get("format", "carousel")
    brief["visual"] = brief.get("visual") or session.get("visual", "pure_html")
    write_json(os.path.join(rdir, "brief.json"), brief)
    save_brief(brief); save_session(session)
    return rid, rdir


def _run_json(script, args, timeout=300):
    p = subprocess.run([sys.executable, os.path.join(HERE, script)] + args, capture_output=True, text=True, timeout=timeout)
    raw = (p.stdout or "").strip()
    try:
        return p.returncode, (json.loads(raw) if raw else {})
    except Exception:
        try:
            return p.returncode, json.loads(raw.splitlines()[-1])
        except Exception:
            return p.returncode, {"ok": p.returncode == 0, "error": (p.stderr or p.stdout)[-200:]}


def _slides_from_copy(copy, count):
    text = str(copy or "").strip()
    if not text:
        return [{"headline": "Your idea here", "subline": ""}]
    chunks = [c.strip() for c in re.split(r"\n+|(?<=[.!?])\s+", text) if c.strip()]
    nums = re.findall(r"\d+", str(count))
    if nums:
        n = max(int(x) for x in nums) if ("-" in str(count) or "to" in str(count)) else int(nums[0])
    else:
        n = max(1, len(chunks))
    n = max(1, n)
    if len(chunks) < n:
        words = text.split()
        chunks = [" ".join(words[i:i + max(1, len(words) // n)]) for i in range(0, len(words), max(1, len(words) // n))]
    while len(chunks) < n:
        chunks.append(chunks[-1] if chunks else " ")
    out = []
    for c in chunks[:n]:
        if ":" in c and len(c.split(":", 1)[1].strip()) > 8:
            h, sub = c.split(":", 1)
        elif ". " in c:
            parts = c.split(". ", 1)
            h, sub = parts[0] + ".", parts[1]
        else:
            h, sub = c, ""
        out.append({"headline": h.strip()[:90], "subline": sub.strip()[:140], "image_prompt": "", "visual_mode": ""})
    return out


def _trixel_index_compact():
    try:
        rc, res = _run_json("trixel_lookup.py", ["--index"], 20)
        return res if isinstance(res, list) else []
    except Exception:
        return []


trixel_terms = r"trixel|price|pricing|cost|service|website|store|bot|package|quote|naira|₦|catalog|file|landing|redesign|migration|telegram|ecommerce|e-commerce"


def _route(text, session, brief):
    low = text.lower()
    # deterministic fast routes for explicit Trixel requests
    if "trixel" in low or re.search(trixel_terms, low):
        if re.search(r"pick any|any service|random service|next service", low) and re.search(r"create|make|post|draft|write", low):
            return {"mode": "partial_pipeline", "action": "trixel_next_post", "params": {"query": text[:120]},
                    "confirmation": "Picked next Trixel service and creating a fresh Trixel run"}
        if re.search(r"what services|which services|list .*services|services .*offer|catalog|\bvm\b|\bfile\b|trixel.*file|file.*trixel", low) and not re.search(r"create|make|post|draft|write", low):
            return {"mode": "partial_pipeline", "action": "trixel_index", "params": {"query": text[:120]},
                    "confirmation": "Pulled the real Trixel service catalog and prices"}
    cmds = ["answer_current", "partial_pipeline", "custom_task"]
    tail = {"user_text": text[:1000], "active_context": {
        "track": session.get("track"), "format": session.get("format"), "slide_count": brief.get("slide_count") or session.get("slide_count"),
        "color_mood": brief.get("color_mood") or session.get("color_mood"), "visual": brief.get("visual") or session.get("visual"),
        "stage": session.get("stage"), "awaiting": session.get("awaiting"), "run_id": session.get("run_id"),
        "idea": (brief.get("idea") or "")[:300], "custom_style": (brief.get("custom_style") or "")[:150],
    }, "allowed_modes": cmds}
    if re.search(trixel_terms, low):
        tail["trixel_services_index"] = _trixel_index_compact()
    try:
        content, usage = writer.call_sail(INTENT_SYSTEM, json.dumps(tail, ensure_ascii=False), tier="asap",
                                          mode="intent", run_id=session.get("run_id", ""), max_tokens=350, temperature=0.1)
        d = writer.parse_json_text(content)
        if d.get("mode") not in cmds:
            raise ValueError("bad mode")
        return d
    except Exception:
        return {"mode": "custom_task", "action": "chat", "params": {}, "confirmation": "Answered directly"}


def _exec_partial(action, params, text, session, brief, confirmation):
    action = (action or "").lower()
    if action in ("research_only", "research"):
        rid, _ = _ensure_run(session, brief)
        topic = (params.get("topic") or brief.get("idea") or text)[:120]
        args = ["--topic", topic, "--run-id", rid]
        if params.get("dry_run") or re.search(r"dry[- ]run", text, re.I):
            args.append("--dry-run")
        _live_note(session, f"Researching via Exa + Monid · {rid}")
        rc, res = _run_json("research.py", args, 240)
        flow.show_research_card(session, rid, note="✓ " + confirmation)
        return
    if action in ("hooks_only", "hooks"):
        rid, _ = _ensure_run(session, brief)
        if not os.path.exists(os.path.join(ROOT, "runs", rid, "02_facts.json")):
            write_json(os.path.join(ROOT, "runs", rid, "02_facts.json"), {"dry_run": True, "exa": {}, "monid": {}})
        count = params.get("count") or 3
        try:
            count = max(1, min(8, int(count)))
        except Exception:
            count = 3
        _live_note(session, f"Writing {count} hooks · {rid}")
        args = ["--mode", "hooks", "--run-id", rid, "--count", str(count)]
        if params.get("note"):
            args += ["--note", str(params["note"])[:250]]
        rc, res = _run_json("writer.py", args, 720)
        if not res.get("ok"):
            _panel(session, "Hook writer failed: " + str(res.get("error", ""))[:180], _next_kb())
            return
        flow.show_hooks_picker(session, rid, notice="✓ " + confirmation)
        return
    if action in ("design_only", "design", "render"):
        copy = params.get("copy") or (re.search(r"(?:exact copy|exact text|copy)\s*[:\-]?\s*(.+)", text, re.I | re.S).group(1) if re.search(r"exact copy|exact text", text, re.I) else "")
        count = params.get("slide_count") or brief.get("slide_count") or 4
        explicit_copy = bool(copy) and bool(re.search(r"exact copy|exact text|skip research|from this copy|copy\s*:", text, re.I))
        if explicit_copy:
            # new topic/copy => brand-new run, never overwrite existing draft
            track = session.get("track") or brief.get("track") or "trixel"
            rid = datetime.now().strftime("%Y%m%d-%H%M%S") + f"-{track}"
            rdir = os.path.join(ROOT, "runs", rid)
            os.makedirs(os.path.join(rdir, "input"), exist_ok=True)
            new_b = dict(brief); new_b.update({"track": track, "idea": copy[:400], "format": "single_card" if str(count) == "1" else "carousel", "slide_count": str(count)})
            slides = _slides_from_copy(copy, count)
            fmt = "single_card" if len(slides) == 1 else "carousel"
            draft = {"track": track, "format": fmt, "slides": slides, "visual_mode": new_b.get("visual", "pure_html"), "hook": slides[0]["headline"]}
            write_json(os.path.join(rdir, "brief.json"), new_b)
            write_json(os.path.join(rdir, "04_draft.json"), {"run_id": rid, "draft": draft})
            write_json(os.path.join(rdir, "02_facts.json"), {"dry_run": True, "exa": {}, "monid": {}})
            brief = new_b; write_json(os.path.join(ROOT, "state", "brief.json"), brief)
            session["run_id"] = rid; session["format"] = fmt; session["idea"] = copy[:400]; save_session(session)
        else:
            rid, rdir = _ensure_run(session, brief)
            if not os.path.isfile(os.path.join(rdir, "04_draft.json")):
                # never build a thin chopped-brief draft; run real hooks + draft instead
                _live_note(session, f"Creating hooks/draft first · {rid}")
                _run_json("writer.py", ["--mode", "hooks", "--run-id", rid, "--count", "3"], 720)
                _run_json("writer.py", ["--mode", "draft", "--run-id", rid, "--hook-index", "1"], 720)
            write_json(os.path.join(rdir, "brief.json"), brief)
        ok = flow._render_and_send(session, brief, log_approved=False, note="✓ " + confirmation)
        if not ok:
            _panel(session, "✓ " + confirmation + "\nRender did not complete.", _next_kb())
        return
    if action == "trixel_lookup":
        q = params.get("query") or text
        rc, res = _run_json("trixel_lookup.py", [str(q)[:120]], 30)
        if res.get("ok"):
            svc = res.get("service", {})
            price = svc.get("price", svc.get("price_min"))
            msg = f"✓ {confirmation}\n{svc.get('name')}: ₦{price:,}" if isinstance(price, int) else f"✓ {confirmation}\n{svc.get('name')} — custom quote"
            if svc.get("inclusions"):
                msg += "\nIncludes: " + ", ".join(svc["inclusions"][:5])
            if svc.get("exclusions"):
                msg += "\nExcludes: " + ", ".join(svc["exclusions"][:4])
        else:
            msg = f"✓ {confirmation}\n" + str(res.get("message") or "No exact service match.")
        _panel(session, msg[:900], _next_kb())
        return
    if action == "scan_builds":
        rc, res = _run_json("scan_builds.py", ["--days", "7"], 60)
        lines = [f"✓ {confirmation}", f"This week: {res.get('total_commits', 0)} commits"]
        for r in (res.get("repos") or [])[:5]:
            lines.append(f"{r['repo']} · {r['count']}")
        _panel(session, "\n".join(lines[:8]), _next_kb())
        return
    if action == "qa_check":
        rid = session.get("run_id")
        if not rid or not os.path.isfile(os.path.join(ROOT, "runs", rid, "04_draft.json")):
            _panel(session, "✓ " + confirmation + "\nNo draft found to QA.", _next_kb()); return
        rdir = os.path.join(ROOT, "runs", rid)
        rc, res = _run_json("qa_gate.py", ["--draft", os.path.join(rdir, "04_draft.json"), "--facts", os.path.join(rdir, "02_facts.json"), "--track", session.get("track", "personal")], 120)
        status = "PASS" if res.get("passed") else "FAIL — " + "; ".join(res.get("failures", []))[:220]
        _panel(session, f"✓ {confirmation}\nQA: {status}", _next_kb())
        return
    if action == "pricing_reply":
        q = params.get("query") or text
        rc, res = _run_json("trixel_lookup.py", [str(q)[:120]], 30)
        extra = "\nCatalog lookup: " + json.dumps(res, ensure_ascii=False)[:1200]
        reply = chat.handle_chat(text + extra, session, brief)
        _panel(session, f"✓ {confirmation}\n\n{reply}"[:3500], _next_kb())
        return
    if action in ("trixel_index", "list_services", "trixel_lookup_list"):
        rc, res = _run_json("trixel_lookup.py", ["--list"], 30)
        lines = ["<b>Trixel services — real local catalog</b>"]
        raw = subprocess.run([sys.executable, os.path.join(HERE, "trixel_lookup.py"), "--list"], capture_output=True, text=True, timeout=30).stdout
        items = [ln for ln in raw.splitlines() if ln.strip()]
        for ln in items:
            parts = [x.strip() for x in ln.split("|")]
            if len(parts) == 3:
                lines.append(f"• {parts[1]} — {parts[2]}")
        lines.append(f"Total: {len(items)} services")
        _panel(session, "\n".join(lines)[:3800], _next_kb(), htmlmode=True)
        return
    if action in ("trixel_next_post", "trixel_create_post"):
        rc, res = _run_json("trixel_lookup.py", ["--next"], 30)
        if not res.get("ok"):
            _panel(session, "Could not pick a Trixel service: " + str(res.get("error", ""))[:160], _next_kb()); return
        sid = res.get("id"); svc = res.get("service", {})
        price = svc.get("price", svc.get("price_min"))
        if isinstance(price, int):
            price_txt = "₦" + f"{price:,}"
        elif svc.get("price_min") is not None:
            price_txt = f"₦{int(svc['price_min']):,}–₦{int(svc.get('price_max', svc['price_min'])):,}"
        else:
            price_txt = "custom quote"
        # ALWAYS a brand-new run folder for a new topic
        rid = datetime.now().strftime("%Y%m%d-%H%M%S") + "-trixel"
        rdir = os.path.join(ROOT, "runs", rid)
        if os.path.exists(rdir):
            rid += "-2"; rdir = os.path.join(ROOT, "runs", rid)
        os.makedirs(os.path.join(rdir, "input"), exist_ok=True)
        inc = ", ".join(svc.get("inclusions", [])[:5])
        new_brief = {"track": "trixel", "format": "carousel", "slide_count": "auto", "color_mood": "auto",
                     "visual": "pure_html", "model_tier": session.get("model_tier") or brief.get("model_tier") or "asap",
                     "service_id": sid, "service_name": svc.get("name"), "service_price": price_txt,
                     "idea": f"{svc.get('name')} ({price_txt}): clear scope post covering what is included ({inc[:140]}) and what gets a custom quote.",
                     "created_at": datetime.now().isoformat(timespec="seconds")}
        write_json(os.path.join(rdir, "brief.json"), new_brief)
        write_json(os.path.join(rdir, "02_facts.json"), {"dry_run": True, "service": new_brief, "exa": {}, "monid": {}})
        write_json(os.path.join(ROOT, "state", "brief.json"), new_brief)
        session.update({"run_id": rid, "track": "trixel", "format": "carousel", "slide_count": "auto",
                        "color_mood": "auto", "visual": "pure_html", "stage": "push", "awaiting": ""})
        save_session(session)
        _panel(session, f"✓ Picked {svc.get('name')} — {price_txt} · fresh run {rid}", _next_kb())
        # hooks then draft hook 1 (asap selection respected)
        _live_note(session, f"Writing hooks · {rid}")
        rc, hres = _run_json("writer.py", ["--mode", "hooks", "--run-id", rid, "--count", "3"], 720)
        if not hres.get("ok"):
            _panel(session, "✓ New Trixel run created but hooks failed: " + str(hres.get("error", ""))[:160], _next_kb()); return
        _live_note(session, f"Drafting hook 1 · {rid}")
        tier = new_brief.get("model_tier", "asap")
        rc, dres = _run_json("writer.py", ["--mode", "draft", "--run-id", rid, "--hook-index", "1", "--tier", tier], 720)
        if not dres.get("ok"):
            flow.show_hooks_picker(session, rid, notice=f"✓ {svc.get('name')} — {price_txt} · hooks ready"); return
        rc, qa = _run_json("qa_gate.py", ["--draft", os.path.join(rdir, "04_draft.json"), "--facts", os.path.join(rdir, "02_facts.json"), "--track", "trixel"], 120)
        flow.show_draft_card(session, rid, qa)
        return
    # fallback custom chat
    reply = chat.handle_chat(text, session, brief)
    _panel(session, f"✓ {confirmation}\n\n{reply}"[:3500], _next_kb())


def _live_note(session, text):
    mid = session.get("status_msg_id")
    if mid:
        r = edit_msg(mid, text)
        if r.get("ok"):
            return
    send_msg(text)


def _direct_action(text, session, brief):
    """Handle short explicit action words typed instead of tapping a button."""
    low = re.sub(r"\s+", " ", str(text or "").strip().lower()).rstrip(".!")
    approve = {"approve", "approve draft", "go ahead", "proceed", "continue", "publish", "post it", "render now", "yes approve"}
    if low in approve:
        stage = session.get("stage")
        if stage == "research":
            flow.continue_hooks(session); return True
        if stage == "hooks":
            flow.show_hooks_picker(session, session.get("run_id")); return True
        flow.do_approve(session, brief); return True
    if low in {"draft", "view draft", "show draft", "walk through", "walkthrough"}:
        flow.show_draft_card(session, session.get("run_id")); return True
    if low in {"swap", "swap hook", "change hook", "different hook", "new hooks"}:
        flow.do_swap(session); return True
    if low in {"alter", "alter draft", "change draft", "edit draft"}:
        if not session.get("run_id") or not os.path.isfile(os.path.join(ROOT, "runs", session["run_id"], "04_draft.json")):
            flow.show_draft_card(session, session.get("run_id")); return True
        session["awaiting"] = "alter_draft"; save_session(session)
        ui._edit_or_send(session, "<b>Alter Draft</b>\nSend the change you want in the draft.", ui._rows([[("Cancel", "w:cancel")]]))
        return True
    m = re.fullmatch(r"(?:pick\s+)?hook\s*([1-8])", low)
    if m:
        flow.do_draft(session, brief, int(m.group(1)), tier=session.get("model_tier") or "asap")
        return True
    return False


def handle_typed(text, session, brief):
    """Entry point for any typed plain text outside explicit direct-input states."""
    if _direct_action(text, session, brief):
        return
    route = _route(text, session, brief)
    mode = route.get("mode", "custom_task")
    action = route.get("action", "chat")
    params = route.get("params") or {}
    confirmation = (route.get("confirmation") or "Handled your message").strip().splitlines()[0][:120]
    if mode == "answer_current":
        _apply_params(session, brief, params)
        stage = session.get("stage")
        rid = session.get("run_id")
        if rid and stage == "hooks":
            flow.alter_hooks(session, text[:300]); return
        if rid and stage == "draft":
            flow.do_draft(session, brief, int(session.get("hook_index", 1)), tier="balanced", alteration=text[:300]); return
        if session.get("stage") == "wizard":
            ui.step6(session, brief, note="✓ " + confirmation)
            return
        _panel(session, "✓ " + confirmation, _next_kb())
        return
    if mode == "partial_pipeline":
        _apply_params(session, brief, params)
        _exec_partial(action, params, text, session, brief, confirmation)
        return
    # custom_task: answer directly, pulling tools if relevant
    extra = ""
    if re.search(r"trixel|price|cost|package|scope", text, re.I):
        rc, res = _run_json("trixel_lookup.py", [text[:100]], 30)
        if res.get("ok"):
            extra = "\nRelevant catalog service: " + json.dumps(res.get("service"), ensure_ascii=False)[:1000]
    reply = chat.handle_chat(text + extra, session, brief)
    _panel(session, f"✓ {confirmation}\n\n{reply}"[:3500], _next_kb())
