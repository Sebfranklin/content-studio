#!/usr/bin/env python3
# DEPRECATED 2026-12-21: the old button flow. Content runs from studio.py
# (Telegram door: content_bot.py). Nothing in the live path imports this file.
"""flow.py - Phase 3 content flow orchestration (history -> research -> hooks -> draft -> QA)."""
import os as _os
import sys as _sys
if True:  # dormant legacy flow: never run, even as __main__ (it sends to the formal chat)
    raise ImportError("legacy content flow is disabled: live doors are studio.py + content_bot.py")
import json, os, re, subprocess, sys, threading
from datetime import datetime, timezone
from bot_lib import *  # noqa: F401,F403

HERE = os.path.dirname(os.path.abspath(__file__))


def run_script(name, args, timeout=720):
    p = subprocess.run([sys.executable, os.path.join(HERE, name)] + args,
                       capture_output=True, text=True, timeout=timeout)
    raw = (p.stdout or "").strip()
    try:
        data = json.loads(raw) if raw else {}
    except Exception:
        try:
            data = json.loads(raw.splitlines()[-1])
        except Exception:
            data = {"ok": False, "error": (p.stderr or p.stdout)[-200:]}
    return p.returncode, data


def history_log(track, slot, pillar, angle, hook, status, reason=""):
    return run_script("history.py", ["log", "--track", track, "--slot", str(slot),
                                     "--pillar", pillar or "", "--angle", angle or "",
                                     "--hook", hook or "", "--status", status, "--reason", reason or ""], 30)


def write_text(p, t):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(t)


def _live(session, text, kb=None, force_new=False, html=False):
    mid = session.get("status_msg_id")
    if mid and not force_new:
        r = edit_msg(mid, text[:4000], kb, parse_mode="HTML" if html else None)
        if r.get("ok"):
            session["last_panel_msg_id"] = mid
            save_session(session)
            return mid
    mid = send_msg(text[:4000], kb, parse_mode="HTML" if html else None)
    if mid:
        clear_panel(session, mid)
        session["status_msg_id"] = mid
        session["last_panel_msg_id"] = mid
        save_session(session)
    return mid


def _hook_brief(brief):
    idea = (brief.get("idea") or "").strip()
    hook = idea.splitlines()[0][:120] if idea else "untitled"
    topic = idea[:80] if idea else (brief.get("repo_seed") or "content")
    return hook, topic


def show_hooks_picker(session, run_id, notice=""):
    rdir = os.path.join(ROOT, "runs", run_id)
    hooks_data = read_json(os.path.join(rdir, "03_hooks.json"), {}) or {}
    hooks = hooks_data.get("hooks") or []
    lines = [f"3-Hook Picker · {run_id}"]
    for h in hooks:
        label = h.get("label", "Hook")
        lines.append(f"{h.get('index', '?')} · {label}: {str(h.get('hook', ''))[:110]}")
    if notice:
        lines.append(notice[:160])
    hook_btns = [{"text": f"Hook {h.get('index', i+1)}", "callback_data": f"hook:{h.get('index', i+1)}"} for i, h in enumerate(hooks)]
    kb_rows = [hook_btns[i:i+3] for i in range(0, len(hook_btns), 3)]
    kb_rows.append([{"text": "New Hooks", "callback_data": "hook:new"}, {"text": "Alter", "callback_data": "hook:alter"}, {"text": "Skip", "callback_data": "hook:skip"}])
    if run_id:
        kb_rows.append([{"text": "View Research", "callback_data": "research:view"}, {"text": "Full Facts", "callback_data": "research:facts"}])
    kb = {"inline_keyboard": kb_rows}
    session["run_id"] = run_id
    session["stage"] = "hooks"
    session["awaiting"] = ""
    save_session(session)
    _live(session, "\n".join(lines)[:4000], kb)


def _research_lines(rid, detail=False):
    rdir = os.path.join(ROOT, "runs", rid)
    facts = read_json(os.path.join(rdir, "02_facts.json"), {}) or {}
    exa = facts.get("exa") or {}
    queries = exa.get("queries") or {}
    lines = ["Research · " + rid]
    q = queries.get("keywords") or facts.get("topic") or ""
    lines.append("Keywords: " + (str(q)[:90] or "n/a"))
    items = []
    for bucket in ("news", "quotes", "keywords"):
        for it in (exa.get(bucket) or []):
            if isinstance(it, dict) and it.get("url"):
                items.append((bucket, it))
    seen = set()
    for bucket, it in items:
        if it["url"] in seen:
            continue
        seen.add(it["url"])
        title = (it.get("title") or "Untitled")[:70]
        dom = it.get("url", "").split("//")[-1].split("/")[0]
        date = it.get("date") or ""
        lines.append(f"• {title} — {dom} ({date})")
        if detail:
            lines.append(f"  {it.get('url','')[:150]}")
        if len(seen) >= (3 if not detail else 4):
            break
    mon = facts.get("monid") or {}
    cands = mon.get("candidates") or []
    if cands:
        c = cands[0]
        lines.append("Monid angle: " + str(c.get("description") or c.get("endpoint") or "")[:95])
    else:
        lines.append("Monid: no candidates returned")
    if not facts.get("dry_run"):
        lines.append("Sources verified with url + date in 02_facts.json")
    else:
        lines.append("Dry-run facts only (no quota spent)")
    return "\n".join(lines[:8])


def show_research_card(session, rid, note=""):
    text = _research_lines(rid, detail=False)
    if note:
        text += "\n" + note[:140]
    kb = {"inline_keyboard": [
        [{"text": "View Research", "callback_data": "research:view"}, {"text": "Full Facts", "callback_data": "research:facts"}],
        [{"text": "Continue Hooks", "callback_data": "research:hooks"}, {"text": "Skip", "callback_data": "research:skip"}],
    ]}
    session["run_id"] = rid; session["stage"] = "research"; session["awaiting"] = ""
    save_session(session)
    _live(session, text, kb)


def send_research_details(session):
    rid = session.get("run_id")
    if not rid:
        send_msg("No active research run."); return
    text = _research_lines(rid, detail=True)
    kb = {"inline_keyboard": [
        [{"text": "Full Facts", "callback_data": "research:facts"}, {"text": "Continue Hooks", "callback_data": "research:hooks"}],
        [{"text": "Menu", "callback_data": "w:menu"}, {"text": "Cancel", "callback_data": "w:cancel"}],
    ]}
    _live(session, text, kb, force_new=True)


def send_full_facts(session):
    rid = session.get("run_id")
    if not rid:
        send_msg("No active research run."); return
    rdir = os.path.join(ROOT, "runs", rid)
    facts = read_json(os.path.join(rdir, "02_facts.json"), {}) or {}
    md_path = os.path.join(rdir, "02_facts.md")
    lines = [f"# Facts · {rid}", f"Topic: {facts.get('topic','')}", ""]
    exa = facts.get("exa") or {}
    for bucket in ("keywords", "news", "quotes"):
        lines.append(f"## {bucket}")
        for it in (exa.get(bucket) or []):
            if isinstance(it, dict):
                lines.append(f"- {it.get('title','')} | {it.get('url','')} | {it.get('date','')}")
                if it.get("snippet"):
                    lines.append(f"  {it['snippet']}")
        lines.append("")
    mon = facts.get("monid") or {}
    lines.append("## monid")
    for c in mon.get("candidates") or []:
        lines.append(f"- {c.get('provider')} / {c.get('endpoint')}: {c.get('description','')}")
    write_text(md_path, "\n".join(lines))
    paths = [p for p in (os.path.join(rdir, "02_facts.json"), md_path) if os.path.isfile(p)]
    chat_id = env("TELEGRAM_CHAT_ID")
    for p in paths:
        mime = "application/json" if p.endswith(".json") else "text/markdown"
        tg_multipart("sendDocument", {"chat_id": chat_id}, [("document", p, mime)])
    send_msg("Full facts sent: 02_facts.json + 02_facts.md")


def continue_hooks(session):
    rid = session.get("run_id")
    if not rid:
        send_msg("No active run."); return
    _live(session, f"Writing 3 hooks with Sail flex · {rid}")
    rc, hk = run_script("writer.py", ["--mode", "hooks", "--run-id", rid], 720)
    if not hk.get("ok"):
        _live(session, "Hook writer failed: " + str(hk.get("error", "unknown"))[:300])
        return
    show_hooks_picker(session, rid)


def do_push(session, brief):
    # new topic => brand-new run folder, never overwrite an older draft
    old_rid = session.get("run_id")
    if old_rid:
        old_brief = read_json(os.path.join(ROOT, "runs", old_rid, "brief.json"), {}) or {}
        if (old_brief.get("idea") or "").strip() and (old_brief.get("idea") or "").strip() != (brief.get("idea") or "").strip():
            session["run_id"] = ""
            save_session(session)
    rdir = ensure_run_dir(session)
    track = session.get("track", "personal")
    brief["track"] = track
    brief["format"] = session.get("format")
    brief["visual"] = session.get("visual")
    brief["slot"] = session.get("slot")
    write_json(os.path.join(rdir, "brief.json"), brief)
    hook, topic = _hook_brief(brief)
    rid = session["run_id"]

    _live(session, f"1/3 · Checking history · {rid}")
    rc, hdata = run_script("history.py", ["check", "--track", track, "--topic", topic, "--hook", hook], 30)
    write_json(os.path.join(rdir, "history_check.json"), hdata)
    if hdata.get("blocked"):
        _live(session, "History blocked this idea:\n" + "\n".join(hdata.get("reasons", []))[:600])
        return

    _live(session, f"2/3 · Research via Exa + Monid · {rid}")
    dry = bool(brief.get("research_dry_run")) or os.environ.get("CONTENT_RESEARCH_DRY", "") == "1"
    rargs = ["--topic", topic, "--run-id", rid] + (["--dry-run"] if dry else [])
    rc, rdata = run_script("research.py", rargs, 240)
    if not rdata.get("ok") and not dry:
        log("research issue " + str(rdata.get("errors", ""))[:180])

    _live(session, f"3/3 · Packing research summary · {rid}")
    show_research_card(session, rid)


def _preview_draft(d):
    fmt = str(d.get("format", "")).lower()
    lines = []
    if isinstance(d.get("tweets"), list):
        for i, t in enumerate(d["tweets"][:4], 1):
            lines.append(f"{i}. {str(t)[:180]}")
        if len(d["tweets"]) > 4:
            lines.append(f"… +{len(d['tweets']) - 4} more tweets")
    elif isinstance(d.get("slides"), list):
        for i, s in enumerate(d["slides"][:4], 1):
            if isinstance(s, dict):
                line = f"{i}. {s.get('headline', '')}"
                if s.get("subline"):
                    line += " — " + str(s["subline"])
                lines.append(line[:180])
        if len(d["slides"]) > 4:
            lines.append(f"… +{len(d['slides']) - 4} more slides")
    elif fmt == "short_video":
        lines.append("Script: " + str(d.get("script", ""))[:160].replace("\n", " "))
        lines.append("Caption: " + str(d.get("caption", ""))[:120])
        kws = d.get("search_keywords") or []
        if kws:
            lines.append("SEO: " + ", ".join(str(k) for k in kws[:5]))
    else:
        lines.append(json.dumps(d, ensure_ascii=False)[:300])
    return lines


def show_draft_card(session, run_id, qa=None):
    run_id = run_id or session.get("run_id")
    if not run_id or not os.path.isfile(os.path.join(ROOT, "runs", run_id, "04_draft.json")):
        kb = {"inline_keyboard": [
            [{"text": "New Post", "callback_data": "w:new"}, {"text": "Menu", "callback_data": "w:menu"}],
        ]}
        send_msg("No draft yet for this run. Tap New Post, or Push from the wizard.", kb)
        return
    rdir = os.path.join(ROOT, "runs", run_id)
    wrap = read_json(os.path.join(rdir, "04_draft.json"), {}) or {}
    d = wrap.get("draft", wrap)
    if qa is None:
        qa = read_json(os.path.join(rdir, "05_qa.json"), None)
    lines = [f"Draft · {d.get('format', session.get('format'))} · hook {d.get('hook_index', session.get('hook_index', '?'))}"]
    lines.extend(_preview_draft(d))
    if qa:
        if qa.get("passed"):
            lines.append("QA: PASS" + (" (rewritten once)" if qa.get("rewritten") else ""))
        else:
            lines.append("QA: FAIL — " + "; ".join(qa.get("failures", []))[:150])
        for w in (qa.get("warnings") or [])[-1:]:
            if str(w).startswith("WARN:"):
                lines.append(str(w)[:160])
    kb = {"inline_keyboard": [
        [{"text": "Approve", "callback_data": "draft:approve"}, {"text": "Alter", "callback_data": "draft:alter"}],
        [{"text": "Swap Hook", "callback_data": "draft:swap"}, {"text": "Skip", "callback_data": "draft:skip"}],
    ]}
    session["run_id"] = run_id
    session["stage"] = "draft"
    session["awaiting"] = ""
    save_session(session)
    _live(session, "\n".join(lines[:8])[:4000], kb)


def do_draft(session, brief, hook_index, tier="", alteration=""):
    rid = session.get("run_id")
    if not rid:
        _live(session, "No active run. Push an idea first.")
        return
    rdir = os.path.join(ROOT, "runs", rid)
    track = session.get("track", brief.get("track", "personal"))
    tier = tier or session.get("model_tier") or brief.get("model_tier") or "asap"
    _live(session, f"Drafting hook {hook_index} via Sail {tier} · {rid}")
    if alteration:
        brief = read_json(os.path.join(rdir, "brief.json"), brief) or brief
        brief.setdefault("alters", []).append(alteration[:300])
        write_json(os.path.join(rdir, "brief.json"), brief)
        save_brief(brief)
    rc, dr = run_script("writer.py", ["--mode", "draft", "--run-id", rid, "--hook-index", str(hook_index), "--tier", tier], 720)
    if not dr.get("ok"):
        _live(session, "Draft writer failed: " + str(dr.get("error", "unknown"))[:300])
        return
    _live(session, f"Running QA gate · {rid}")
    qrc, qa = run_script("qa_gate.py", ["--draft", os.path.join(rdir, "04_draft.json"),
                                        "--facts", os.path.join(rdir, "02_facts.json"),
                                        "--track", track, "--auto-rewrite"], 300)
    session["hook_index"] = hook_index
    save_session(session)
    show_draft_card(session, rid, qa)


def _final_kb(short=False):
    return {"inline_keyboard": [
        [{"text": "Mark Posted", "callback_data": "final:posted"}, {"text": "Mark Remix", "callback_data": "final:remix"}],
        [{"text": "Add Image & Re-render", "callback_data": "final:addimg"}, {"text": "Flow Prompts", "callback_data": "final:prompts"}, {"text": "Skip", "callback_data": "final:skip"}],
    ]}


def _send_photos(paths):
    chat = env("TELEGRAM_CHAT_ID")
    if len(paths) == 1:
        return tg_multipart("sendPhoto", {"chat_id": chat}, [("photo", paths[0], "image/png")])
    media, files = [], []
    for i, p in enumerate(paths[:10]):
        media.append({"type": "photo", "media": f"attach://f{i}"})
        files.append((f"f{i}", p, "image/png"))
    return tg_multipart("sendMediaGroup", {"chat_id": chat, "media": media}, files)


def _send_docs(paths):
    chat = env("TELEGRAM_CHAT_ID")
    out = []
    for p in paths:
        mime = "application/json" if p.endswith(".json") else "text/plain"
        out.append(tg_multipart("sendDocument", {"chat_id": chat}, [("document", p, mime)]))
    return out


def _weighted_chars(text):
    urls = re.findall(r"https?://\S+|www\.\S+", text, re.I)
    n = len(text)
    for u in urls:
        n = n - len(u) + 23
    return n


def _caption_card(draft, track, brief=None):
    import studio as _studio
    caps = _studio.captions(draft, track, brief or {})
    return f"X caption:\n{caps.get('x', '')}\n\nTikTok caption:\n{caps.get('tiktok', '')}"


def _history_for_draft(session, brief, draft, status, reason):
    rid = session.get("run_id", "")
    rdir = os.path.join(ROOT, "runs", rid) if rid else ""
    hooks = read_json(os.path.join(rdir, "03_hooks.json"), {}) if rdir else {}
    hs = (hooks.get("hooks") or [{}]) if isinstance(hooks, dict) else [{}]
    idx = max(1, int(draft.get("hook_index", session.get("hook_index", 1))))
    h = hs[idx - 1] if idx - 1 < len(hs) and isinstance(hs[idx - 1], dict) else {}
    hook = h.get("hook") or draft.get("hook") or (brief.get("idea") or "untitled")[:120]
    track = session.get("track", brief.get("track", "personal"))
    history_log(track, session.get("slot", ""), session.get("format", ""),
                (brief.get("idea") or "")[:120], hook, status, reason)


def _render_and_send(session, brief, log_approved=True, note=""):
    rid = session.get("run_id")
    if not rid:
        _live(session, "No active run."); return False
    rdir = os.path.join(ROOT, "runs", rid)
    if not os.path.isfile(os.path.join(rdir, "04_draft.json")):
        _live(session, "No draft found for this run. Tap New Post or Push from the wizard.", None)
        return False
    wrap = read_json(os.path.join(rdir, "04_draft.json"), {}) or {}
    draft = wrap.get("draft", wrap) if isinstance(wrap, dict) else {}
    fmt = str(draft.get("format", session.get("format", "single_card"))).lower()
    track = session.get("track", brief.get("track", "personal"))
    if log_approved:
        _history_for_draft(session, brief, draft, "approved", "approved via bot")
    _live(session, f"Rendering {rid} · {fmt}")

    if fmt in ("carousel", "single_card", "carousel_1x1"):
        ratio = brief.get("ratio") or draft.get("ratio") or "1:1"
        rc, res = run_script("render_carousel.py", ["--run-id", rid, "--ratio", ratio], 900)
        pngs = [o["png"] for o in (res.get("outputs") or []) if os.path.isfile(o.get("png", ""))]
        if not res.get("ok") or not pngs:
            _live(session, "Render failed: " + str(res.get("failures") or res.get("error") or "")[:300])
            return False
        _send_photos(pngs)
        send_msg(_caption_card(draft, track, brief)[:1200])
        card_txt = ((note + "\n") if note else "") + f"Rendered {len(pngs)} PNG(s) · {rid}\nPick an action:"
        mid = send_msg(card_txt, _final_kb(False))
        if mid:
            clear_panel(session, mid)
            session["status_msg_id"] = mid
            session["last_panel_msg_id"] = mid
        session["stage"] = "rendered"; save_session(session)
        return True

    if fmt == "short_video":
        ratio = brief.get("ratio") or draft.get("ratio") or "9:16"
        rc, res = run_script("build_shorts_pack.py", ["--run-id", rid, "--ratio", ratio], 300)
        if not res.get("ok"):
            _live(session, "Shorts pack failed: " + str(res.get("validation_errors") or res.get("error") or "")[:300])
            return False
        outdir = os.path.join(rdir, "shorts")
        docs = [os.path.join(outdir, f) for f in ("videen_ops.json", "tts_style.txt", "tts_assemblyai.txt", "image_prompts.txt")
                if os.path.isfile(os.path.join(outdir, f))]
        _send_docs(docs)
        send_msg(_caption_card(draft, track, brief)[:1200])
        card_txt = ((note + "\n") if note else "") + f"Shorts pack ready · {rid}\nFiles: " + ", ".join(os.path.basename(x) for x in docs)
        mid = send_msg(card_txt, _final_kb(False))
        if mid:
            clear_panel(session, mid)
            session["status_msg_id"] = mid
            session["last_panel_msg_id"] = mid
        session["stage"] = "rendered"; save_session(session)
        return True

    # x_post / x_thread
    tweets = draft.get("tweets") or [draft.get("hook") or ""]
    lines = [f"Tweet block · {rid}"]
    for i, t in enumerate(tweets[:8], 1):
        wc = _weighted_chars(str(t))
        lines.append(f"{i}. ({wc}/280) {str(t)}")
    if len(tweets) > 8:
        lines.append(f"… +{len(tweets) - 8} more tweets in 04_draft.json")
    send_msg("\n".join(lines)[:3800])
    card_txt = ((note + "\n") if note else "") + f"Copy-ready X block sent · {rid}\nPick an action:"
    mid = send_msg(card_txt, _final_kb(False))
    if mid:
        clear_panel(session, mid)
        session["status_msg_id"] = mid
        session["last_panel_msg_id"] = mid
    session["stage"] = "rendered"; save_session(session)
    return True


def do_approve(session, brief):
    _render_and_send(session, brief, log_approved=True)


def rerender(session, brief):
    _render_and_send(session, brief, log_approved=False)


def mark_final(session, brief, status):
    rid = session.get("run_id", "")
    rdir = os.path.join(ROOT, "runs", rid) if rid else ""
    wrap = read_json(os.path.join(rdir, "04_draft.json"), {}) if rdir else {}
    draft = wrap.get("draft", wrap) if isinstance(wrap, dict) else {}
    _history_for_draft(session, brief, draft, status, f"marked {status} via bot")
    def _backup():
        try:
            rc, res = run_script("backup_and_clean.py", ["--run-id", rid], 600)
            log(f"backup {rid} ok={res.get('ok')} err={str(res.get('error',''))[:120]}")
        except Exception as e:
            log("backup error " + str(e)[:150])
    if rid:
        threading.Thread(target=_backup, daemon=True).start()
    _live(session, f"Marked {status} · {rid}\nLogged via history.py; Dropbox backup running in background.", None)


def send_flow_prompts(session, brief):
    rid = session.get("run_id", "")
    rdir = os.path.join(ROOT, "runs", rid) if rid else ""
    wrap = read_json(os.path.join(rdir, "04_draft.json"), {}) if rdir else {}
    draft = wrap.get("draft", wrap) if isinstance(wrap, dict) else {}
    prompts = []
    for i, s in enumerate(draft.get("slides") or [], 1):
        if isinstance(s, dict) and s.get("image_prompt"):
            prompts.append(f"Slide {i}: {s['image_prompt']}")
    if not prompts:
        p = os.path.join(rdir, "shorts", "image_prompts.txt") if rdir else ""
        if p and os.path.isfile(p):
            prompts = [l.strip() for l in open(p, encoding="utf-8") if l.strip()]
    if not prompts:
        prompts = [f"Scene {i+1}: {str(s.get('visual') or s.get('on_screen') or draft.get('hook', ''))}"
                   for i, s in enumerate(draft.get("scenes") or [{"visual": draft.get("hook", "")}])]
    visual = str(brief.get("visual") or draft.get("visual_mode") or "")
    lines = ["Flow Prompts · " + rid]
    lines.extend(prompts[:12])
    if "stickman" in visual:
        # A reference that is not a readable picture cannot be attached, so say that
        # here instead of telling the agent to attach a missing path (B-48).
        ref = os.path.join(ROOT, "assets", "personal", "stickman-ref.png")
        try:
            import visual_check
            chk = visual_check.check_local_attachments([ref])
        except Exception as e:
            chk = {"ok": False, "bad": [{"path": ref, "why": str(e)[:100]}]}
        if chk.get("ok"):
            lines.append("Stickman mode is ON: attach %s as reference." % ref)
        else:
            why = (chk.get("bad") or [{}])[0].get("why", "unknown")
            lines.append("Stickman mode is ON but the reference is NOT usable (%s): %s" % (why, ref))
    lines.append("Generate via the google-flow skill (local headed Chromium/CDP) and save images into runs/" + rid + "/input/.")
    send_msg("\n".join(lines)[:3800])

def do_swap(session):
    rid = session.get("run_id")
    if not rid:
        send_msg("No active run. Push an idea first.")
        return
    show_hooks_picker(session, rid)


def do_prep():
    day = now_wat().strftime("%Y%m%d")
    rid = day + "-prep"
    pdir = os.path.join(ROOT, "runs", rid)
    os.makedirs(os.path.join(pdir, "input"), exist_ok=True)
    rows = today_slot_rows()
    write_json(os.path.join(pdir, "meta.json"), {
        "date_wat": day, "slots": rows,
        "prepared_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })
    rc, res = run_script("writer.py", ["--mode", "pitches", "--run-id", rid], 720)
    log(f"cron prep {rid} ok={res.get('ok')} err={str(res.get('error', ''))[:120]}")
    return rid, res


def ensure_prep_today():
    day = now_wat().strftime("%Y%m%d")
    rid = day + "-prep"
    p = os.path.join(ROOT, "runs", rid, "digest.json")
    if not os.path.exists(p):
        do_prep()
    return rid


def alter_hooks(session, note):
    rid = session.get("run_id")
    if not rid:
        _live(session, "No active run. Push an idea first.")
        return
    rdir = os.path.join(ROOT, "runs", rid)
    old = os.path.join(rdir, "03_hooks.json")
    _live(session, f"Rewriting 3 hooks with note · {rid}")
    rc, res = run_script("writer.py", ["--mode", "hooks", "--run-id", rid, "--exclude", old, "--note", note], 720)
    if not res.get("ok"):
        _live(session, "Hook rewrite failed: " + str(res.get("error", ""))[:200])
        return
    show_hooks_picker(session, rid)
