#!/usr/bin/env python3
"""studio.py - one chat-first helper for social content.

Usage:
  studio.py new --track personal --slot 1 --idea "..." [--format single_card] [--visual pure_html] [--count auto] [--mood auto] [--tier asap]
  studio.py research RUN_ID [--topic "..."]
  studio.py hooks RUN_ID [--count 3] [--note "..."] [--external-hooks hooks.json]
  studio.py draft RUN_ID --hook 1 [--note "..."] [--tier asap] [--external-draft JSON] [--no-llm]
  studio.py render RUN_ID [--ratio 1:1]
  studio.py drop RUN_ID [--reason "..."]
  studio.py posted RUN_ID
  studio.py normalize RUN_ID
  studio.py status RUN_ID
  studio.py ticket RUN_ID TICKET.md OPEN|DONE|BLOCKED [--evidence "..."]
  studio.py suggest TRACK SLOT [--refresh] [--external-suggest suggestions.json]
  studio.py remind TRACK SLOT [--dry-run]

Each run lives in runs/<run_id>/ and uses the existing writer, research,
QA, render and history scripts directly. No Telegram server or shared state.

A driving agent (any model, any harness) can supply every piece of thinking with
--external-* and run the whole flow with --no-llm: studio.py then writes nothing
itself and only enforces the brief, the research, QA, history and render gates.
"""
import argparse, re, uuid
import design_html, json, os, shutil, subprocess, sys
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from state_lib import now_wat, today_slot_rows, read_json, write_json  # noqa: E402
import history as hist_mod  # noqa: E402
import run_layout as layout  # noqa: E402


def run_script(name, args, timeout=720):
    try:
        p = subprocess.run([sys.executable, os.path.join(HERE, name)] + [str(x) for x in args],
                           capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return 124, {"ok": False, "error": f"{name} timed out after {timeout}s"}
    raw = (p.stdout or "").strip()
    try:
        data = json.loads(raw) if raw else {}
    except Exception:
        try:
            data = json.loads(raw.splitlines()[-1])
        except Exception:
            data = {"ok": p.returncode == 0, "error": (p.stderr or p.stdout)[-300:]}
    return p.returncode, data


def out(obj, code=0):
    print(json.dumps(obj, ensure_ascii=False, indent=2))
    return code


def fail(message, code=1):
    return out({"ok": False, "error": message}, code)


def mark(rdir, stage, ok, evidence=None, note=""):
    """Ticket evidence is a receipt, never a blocker: a broken ticket write must not
    fail the stage that already worked. Returns what was written, or the error."""
    try:
        return layout.mark_stage(rdir, stage, ok, evidence, note)
    except Exception as e:
        return {"ok": False, "error": str(e)[:200]}


def run_dir(rid):
    if not rid or os.path.basename(rid) != rid:
        raise ValueError("bad run id")
    path = os.path.join(ROOT, "runs", rid)
    if not os.path.isdir(path):
        raise ValueError(f"run not found: {rid}")
    return path


def slot_row(track, slot):
    for r in today_slot_rows():
        if r.get("track") == track and str(r.get("slot")) == str(slot):
            return r
    return {}


def load_run(rid):
    rdir = run_dir(rid)
    brief = read_json(os.path.join(rdir, "brief.json"), {}) or {}
    wrap = read_json(os.path.join(rdir, "04_draft.json"), {}) or {}
    draft = wrap.get("draft", wrap) if isinstance(wrap, dict) else {}
    hooks = read_json(os.path.join(rdir, "03_hooks.json"), {}) or {}
    return rdir, brief, draft, hooks


def chosen_hook(draft, hooks, brief):
    hs = hooks.get("hooks") or []
    try:
        i = int(draft.get("hook_index", 1)) - 1
        if 0 <= i < len(hs):
            return hs[i].get("hook") or draft.get("hook") or ""
    except Exception:
        pass
    return draft.get("hook") or (brief.get("idea") or "")[:120]


def _dynamic_tags(draft, brief=None):
    raw_tags = []
    for src in (brief if isinstance(brief, dict) else {}, draft):
        if not isinstance(src, dict):
            continue
        for key in ("hashtags", "tags"):
            v = src.get(key)
            if isinstance(v, str):
                raw_tags = v.split(); break
            if isinstance(v, list):
                raw_tags = [str(x) for x in v]; break
        if raw_tags: break
    return " ".join((t if t.startswith("#") else "#" + t) for t in raw_tags if str(t).strip())


def _with_tags(body, tags, limit):
    body = str(body or "").strip()
    tag_list = str(tags or "").split()
    if not tag_list:
        return body[:limit]
    # keep whole tags; only drop trailing whole tags if the tags alone exceed the limit
    while tag_list and len(" ".join(tag_list)) > limit:
        tag_list.pop()
    if not tag_list:
        return body[:limit]
    t = " ".join(tag_list)
    room = max(0, limit - len(t) - 1)
    return (body[:room].rstrip() + " " + t).strip()[:limit]


def _truncate_caption(cap, limit):
    """Trim a caption to limit while keeping trailing hashtags whole."""
    cap = str(cap or "").strip()
    if len(cap) <= limit:
        return cap
    m = re.search(r"((?:\s+#[^\s#]+)+)\s*$", cap)
    if m:
        return _with_tags(cap[:m.start()], m.group(1).strip(), limit)
    return cap[:limit]


def captions(draft, track, brief=None):
    fmt = str(draft.get("format", "")).lower()
    tags = _dynamic_tags(draft, brief)
    if fmt == "short_video":
        cap = str(draft.get("caption", "")).strip()
        if tags and tags not in cap:
            m = re.search(r"((?:\s+#[^\s#]+)+)\s*$", cap)
            if m:
                inline_tags = m.group(1).strip()
                combined = (inline_tags + " " + tags).strip()
                cap = _with_tags(cap[:m.start()], combined, 280)
            else:
                cap = _with_tags(cap, tags, 280)
        else:
            cap = _truncate_caption(cap, 280)
        return {"x": str(draft.get("hook", "")).strip()[:260],
                "tiktok": cap}
    slides = draft.get("slides") or []
    head = sub = ""
    if slides and isinstance(slides[0], dict):
        head = str(slides[0].get("headline", "")).strip()
        sub = str(slides[0].get("subline", "")).strip()
    head = head or str(draft.get("hook", "")).strip()
    if fmt in ("carousel", "carousel_1x1"):
        sub = ""
    elif not sub and len(slides) > 1 and isinstance(slides[1], dict):
        sub = str(slides[1].get("headline", "")).strip()
    xt = (head + (" - " + sub if sub else ""))[:270]
    return {"x": xt, "tiktok": _with_tags((head + " " + sub).strip(), tags, 300)}


def log_once(rid, brief, draft, hooks, status):
    track = brief.get("track") or "personal"
    hook = chosen_hook(draft, hooks, brief)
    reason = f"{status} chat {rid}"
    slot = brief.get("slot", "")
    pillar = brief.get("pillar") or slot_row(track, slot).get("pillar", "")
    row = {
        "id": "h_" + __import__("uuid").uuid4().hex[:10],
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "slot": str(slot), "pillar": pillar, "topic": (brief.get("idea") or "")[:120],
        "angle": (brief.get("idea") or "")[:120], "hook": hook,
        "hook_hash": hist_mod.h(hook), "example_hash": "",
        "status": status, "reason": reason, "metrics": {},
    }
    appended, _p = hist_mod.dedupe_append_locked(track, row)
    if not appended:
        return {"ok": True, "skipped": True, "reason": reason}
    return {"ok": True, "logged": row["id"], "date": row["date"], "status": status}


SUGGEST_PATH = os.path.join(ROOT, "state", "suggestions.json")
SUGGEST_LOCK = SUGGEST_PATH + ".lock"


class _SuggestLock:
    def __enter__(self):
        import fcntl as _f
        os.makedirs(os.path.dirname(SUGGEST_LOCK), exist_ok=True)
        self._fh = open(SUGGEST_LOCK, "a+", encoding="utf-8")
        _f.flock(self._fh.fileno(), _f.LOCK_EX)
        return self
    def __exit__(self, *exc):
        import fcntl as _f
        try: _f.flock(self._fh.fileno(), _f.LOCK_UN)
        finally: self._fh.close()


def suggestion_key(track, slot):
    return now_wat().strftime("%Y-%m-%d") + f":{track}:{slot}"


def load_suggestions(track, slot):
    data = read_json(SUGGEST_PATH, {}) or {}
    return data.get(suggestion_key(track, slot)) if isinstance(data, dict) else None


def make_suggestions(track, slot):
    import writer
    row = slot_row(track, slot)
    system = writer.SYSTEM_PREFIX.get(track, writer.SYSTEM_PREFIX["personal"])
    tail = {
        "task": "suggest_post_ideas", "track": track, "slot": str(slot),
        "time_wat": row.get("time") or "", "weekday": now_wat().strftime("%a"),
        "pillar": row.get("pillar") or "?", "count": 3,
        "history": writer.history_summary(track),
        "schema": {"suggestions": [{"angle": "one specific post angle, <= 30 words"}]},
        "rules": ["3 distinct angles matching the pillar and track voice", "no repeated recent hooks", "no banned phrases"],
    }
    prompt_system = system + "\nYou suggest post ideas only. Return valid JSON only."
    prompt_tail = json.dumps(tail, ensure_ascii=False)
    last_err = None
    data = None
    for _attempt in range(2):
        try:
            content, _usage = writer.call_sail(prompt_system, prompt_tail, tier="asap",
                                               mode="suggest", run_id="", max_tokens=500)
            data = writer.parse_json_text(content)
            if data:
                break
        except Exception as e:
            last_err = e
            data = None
    if not data:
        raise last_err or RuntimeError("empty suggestion response")
    items = data.get("suggestions") or data.get("ideas") or data.get("pitches") or []
    suggestions = []
    for item in items[:3]:
        text = item.get("angle") or item.get("idea") or item.get("pitch") if isinstance(item, dict) else item
        text = str(text or "").strip()
        if text:
            suggestions.append(text[:180])
    if not suggestions:
        raise RuntimeError("model returned no suggestions")
    return suggestions


def get_suggestions(track, slot, refresh=False):
    current = None if refresh else load_suggestions(track, slot)
    if current and current.get("suggestions"):
        return current
    row = slot_row(track, slot)
    suggestions = make_suggestions(track, slot)
    record = {"track": track, "slot": str(slot), "pillar": row.get("pillar") or "?",
              "time": row.get("time") or "", "suggestions": suggestions,
              "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    with _SuggestLock():
        data = read_json(SUGGEST_PATH, {}) or {}
        if not isinstance(data, dict):
            data = {}
        data[suggestion_key(track, slot)] = record
        today = now_wat().strftime("%Y-%m-%d")
        data = {k: v for k, v in data.items() if str(k).startswith(today + ":")}
        write_json(SUGGEST_PATH, data)
    return record


def cmd_suggest(args):
    # External lane: the driving agent offers the angles, nothing is called.
    ext = getattr(args, "external_suggest", "") or ""
    if ext:
        try:
            supplied = json.loads(ext) if ext.lstrip().startswith(("[", "{")) else read_json(ext, None)
        except Exception as e:
            return fail("--external-suggest must be JSON or a path to JSON: " + str(e)[:120])
        items = supplied.get("suggestions") if isinstance(supplied, dict) else supplied
        if not isinstance(items, list) or not items:
            return fail("--external-suggest needs a non-empty list of angles")
        angles = [str(it.get("angle") if isinstance(it, dict) else it).strip()[:180] for it in items[:3]]
        angles = [a for a in angles if a]
        if not angles:
            return fail("--external-suggest items had no angle text")
        row = slot_row(args.track, args.slot)
        record = {"track": args.track, "slot": str(args.slot), "pillar": row.get("pillar") or "?",
                  "time": row.get("time") or "", "suggestions": angles, "external": True,
                  "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        with _SuggestLock():
            data = read_json(SUGGEST_PATH, {}) or {}
            if not isinstance(data, dict):
                data = {}
            data[suggestion_key(args.track, args.slot)] = record
            today = now_wat().strftime("%Y-%m-%d")
            data = {k: v for k, v in data.items() if str(k).startswith(today + ":")}
            write_json(SUGGEST_PATH, data)
        return out({"ok": True, "cached": False, "external": True, "track": args.track,
                    "slot": str(args.slot), "pillar": record["pillar"],
                    "time": record["time"], "suggestions": angles})
    was_cached = bool(load_suggestions(args.track, args.slot)) and not args.refresh
    try:
        rec = get_suggestions(args.track, args.slot, refresh=args.refresh)
    except Exception as e:
        return fail("suggestions failed: " + str(e)[:200], 1)
    return out({"ok": True, "cached": was_cached,
                "track": args.track, "slot": str(args.slot), "pillar": rec.get("pillar"),
                "time": rec.get("time"), "suggestions": rec.get("suggestions")})


def cmd_new(args):
    track = args.track
    if track not in ("personal", "trixel"):
        return fail("track must be personal or trixel")
    if str(args.slot) not in ("1", "2", "3"):
        return fail("slot must be 1, 2 or 3")
    idea = (args.idea or "").strip()
    if not idea:
        return fail("idea is required")
    rc, h = run_script("history.py", ["check", "--track", track,
                                      "--topic", idea[:120], "--hook", ""], 30)
    if h.get("blocked"):
        return out({"ok": False, "blocked": True,
                    "reasons": h.get("reasons", []),
                    "duplicate_matches": h.get("duplicate_matches", [])}, 2)
    # Resume before creating: a second run for the same work is how a retry loses
    # its images, audio and tickets. Resuming is always an exact run id - either
    # --resume names it, or the idea matches one open run and that one is resumed.
    open_runs = layout.in_progress(track)
    target = None
    want = (getattr(args, "resume", "") or "").strip()
    if want:
        target = next((r for r in open_runs if r["run_id"] == want), None)
        if not target:
            return out({"ok": False, "error": "no in-progress run %r on %s" % (want, track),
                        "candidates": open_runs}, 2)
    else:
        matches = [r for r in open_runs if layout.similar_idea(idea, r.get("idea", ""))]
        if len(matches) > 1:
            return out({"ok": False, "ambiguous": True,
                        "error": "more than one open run matches this idea; pass --resume RUN_ID or drop one",
                        "candidates": matches}, 2)
        if len(matches) == 1:
            target = matches[0]
    if target:
        rdir = os.path.join(ROOT, "runs", target["run_id"])
        norm = layout.normalize(rdir)
        return out({"ok": True, "resumed": True, "run_id": target["run_id"], "run_dir": rdir,
                    "stage": target["stage"], "slot": target["slot"], "idea": target["idea"],
                    "age_hours": target["age_hours"],
                    "layout": {k: norm.get(k) for k in ("ok", "missing", "conflicts")},
                    "other_open_runs": [r["run_id"] for r in open_runs
                                        if r["run_id"] != target["run_id"]],
                    "brief": read_json(os.path.join(rdir, "brief.json"), {})})
    import uuid
    rdir = None
    for _ in range(20):
        rid = now_wat().strftime("%Y%m%d-%H%M%S") + "-" + track + "-" + uuid.uuid4().hex[:4]
        cand = os.path.join(ROOT, "runs", rid)
        try:
            os.makedirs(os.path.join(cand, "input"), exist_ok=False)
            rdir = cand
            break
        except FileExistsError:
            continue
    if not rdir:
        return fail("could not allocate a run id")
    row = slot_row(track, args.slot)
    brief = {
        "track": track, "slot": str(args.slot), "pillar": row.get("pillar") or "?",
        "time": row.get("time") or "", "format": args.format, "visual": args.visual,
        "slide_count": args.count, "color_mood": args.mood, "model_tier": args.tier,
        "image_brief": getattr(args, "image", "") or "",
        "image_model": getattr(args, "image_model", "") or "",
        "model": getattr(args, "model", "") or "",
        "custom_style": getattr(args, "style", "") or "",
        "ratio": getattr(args, "ratio", "") or "",
        "hashtags": [h for h in re.split(r"[\s,]+", str(getattr(args, "hashtags", "") or "").strip()) if h] if getattr(args, "hashtags", "") else [],
        "idea": idea[:2000],
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    write_json(os.path.join(rdir, "brief.json"), brief)
    return out({"ok": True, "run_id": rid, "run_dir": rdir, "brief": brief})


def cmd_research(args):
    rdir, brief, _, _ = load_run(args.run_id)
    topic = args.topic or brief.get("idea") or ""
    rc, res = run_script("research.py", ["--topic", topic[:500], "--run-id", args.run_id], 240)
    facts = read_json(os.path.join(rdir, "02_facts.json"), {}) or {}
    sources, seen = [], set()
    exa = facts.get("exa") or {}
    for kind in ("keywords", "news", "quotes"):
        for it in exa.get(kind) or []:
            if isinstance(it, dict) and it.get("url") and it["url"] not in seen:
                seen.add(it["url"])
                sources.append({"kind": kind, "title": it.get("title", ""), "url": it["url"],
                                "date": it.get("date", ""), "snippet": it.get("snippet", "")})
    errors = facts.get("errors") or res.get("errors") or []
    mon = facts.get("monid") or {}
    ok = bool(res.get("ok")) and not errors
    if ok:
        layout.mark_stage(rdir, "research", True,
                          ["02_facts.json: %d dated sources" % len(sources)],
                          note="research validated")
    else:
        layout.mark_stage(rdir, "research", False, ["errors: " + str(errors)[:200]],
                          note="research failed")
    return out({"ok": ok, "run_id": args.run_id,
                "source_count": len(sources), "sources": sources[:6],
                "monid": mon.get("candidates", [])[:2], "errors": errors}, 0 if ok else 1)


def facts_source_count(facts):
    """Count real dated sources in 02_facts.json (Exa lists + TinyFish/TikTok/X if present)."""
    if not isinstance(facts, dict) or facts.get("dry_run"):
        return 0
    n = 0
    exa = facts.get("exa") or {}
    for kind in ("keywords", "news", "quotes"):
        for it in exa.get(kind) or []:
            if isinstance(it, dict) and str(it.get("url", "")).startswith("http"):
                n += 1
    for key in ("tiktok", "x", "tinyfish"):
        rows = facts.get(key)
        if not isinstance(rows, list):
            continue
        for it in rows:
            if isinstance(it, dict) and (str(it.get("url", "")).startswith("http") or it.get("text")):
                n += 1
    return n


def cmd_hooks(args):
    rdir, brief, _, _ = load_run(args.run_id)
    set_stage(rdir, "hooks_started")
    # External lane: the driving agent wrote the hooks, so no provider is called.
    # They pass the same shape and the same fact-grounding rule as writer.py.
    ext = getattr(args, "external_hooks", "") or ""
    if ext:
        try:
            supplied = json.loads(ext) if ext.lstrip().startswith(("[", "{")) else read_json(ext, None)
        except Exception as e:
            return fail("--external-hooks must be JSON or a path to JSON: " + str(e)[:120])
        rows = supplied.get("hooks") if isinstance(supplied, dict) else supplied
        if not isinstance(rows, list) or not rows:
            return fail("--external-hooks needs a non-empty list of {hook, label, why}")
        facts_doc = read_json(os.path.join(rdir, "02_facts.json"), {}) or {}
        real = {}
        for bucket in ("tinyfish", "external"):
            items = facts_doc.get(bucket)
            if not isinstance(items, list):
                # "external": true is the marker this lane writes, not a row list
                continue
            for it in items:
                if isinstance(it, dict) and it.get("url"):
                    real[it["url"]] = it
        for b in ("keywords", "news", "quotes"):
            for it in ((facts_doc.get("exa") or {}).get(b) or []):
                if isinstance(it, dict) and it.get("url"):
                    real[it["url"]] = it
        hooks = []
        for i, row in enumerate(rows[:args.count], 1):
            if not isinstance(row, dict) or not str(row.get("hook") or "").strip():
                return fail("hook %d has no 'hook' text" % i)
            cited = []
            for f in row.get("facts") or []:
                if isinstance(f, dict) and f.get("url") in real and f.get("date"):
                    cited.append(f)
            hooks.append({"index": i,
                          "label": row.get("label") or "",
                          "hook": str(row["hook"])[:300],
                          "why": str(row.get("why") or "")[:300],
                          "keywords": row.get("keywords") or [],
                          "facts": cited[:2]})
        out_obj = {"run_id": args.run_id, "track": brief.get("track", "personal"),
                   "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                   "hooks": hooks, "external": True,
                   "usage": {"model": "external", "provider": "driver"}}
        write_json(os.path.join(rdir, "03_hooks.json"), out_obj)
        mark(rdir, "hooks", True, ["03_hooks.json: %d hooks (external)" % len(hooks)])
        return out({"ok": True, "run_id": args.run_id, "external": True, "hooks": hooks})
    fpath = os.path.join(rdir, "02_facts.json")
    facts = read_json(fpath, {}) or {}
    if facts_source_count(facts) == 0 and os.environ.get("CONTENT_SKIP_RESEARCH", "") != "1":
        # Never write a fake dry-run facts file: run research automatically instead.
        topic = (brief.get("idea") or "")[:500]
        run_script("research.py", ["--topic", topic, "--run-id", args.run_id], 240)
        facts = read_json(fpath, {}) or {}
    if facts_source_count(facts) == 0:
        return fail("research required: no sources in 02_facts.json; run studio.py research " + args.run_id)
    cmd = ["--mode", "hooks", "--run-id", args.run_id, "--count", str(args.count)]
    if args.note:
        cmd += ["--note", args.note[:300]]
    rc, res = run_script("writer.py", cmd, 720)
    if not res.get("ok"):
        return fail("hook writer failed: " + str(res.get("error", ""))[:300])
    hooks = (read_json(os.path.join(rdir, "03_hooks.json"), {}) or {}).get("hooks") or []
    mark(rdir, "hooks", True, ["03_hooks.json: %d hooks" % len(hooks)])
    return out({"ok": True, "run_id": args.run_id, "hooks": hooks})


def approve_spoken(rdir):
    """A passed draft IS the spoken body: write 04_script.md and 07_tts.txt from it and
    record their hashes, so the script the critic reads is the script the voice speaks.

    Before this, the script was a hand edit nobody hashed and QA reviewed the draft (§D4)."""
    import qa_gate
    res = qa_gate.write_spoken_files(rdir)
    if res.get("ok"):
        res["lineage"] = qa_gate.record_lineage(rdir).get("lineage")
    return res


def draft_gate(rdir, qa):
    """A draft closes only on QA AND a current script-bound critic PASS plus a bound
    fact-check. A generic ticket PASS is not a critic verdict (§D3)."""
    import qa_gate
    ready, problems = qa_gate.draft_ready(rdir)
    if not qa.get("passed"):
        problems = ["QA did not pass"] + problems
    return (bool(ready) and bool(qa.get("passed")), problems)


def cmd_draft(args):
    rdir, brief, _, hooks = load_run(args.run_id)
    set_stage(rdir, "draft_started")
    # External lane: let the chat model write the draft itself, then the same QA,
    # history check and render rules apply. No Sail call.
    ext = getattr(args, "external_draft", "") or ""
    if ext:
        try:
            draft_obj = json.loads(ext)
        except Exception as e:
            return fail("--external-draft must be JSON: " + str(e)[:120])
        if not isinstance(draft_obj, dict):
            return fail("--external-draft must be a JSON object")
        draft_obj.setdefault("format", brief.get("format", "single_card"))
        write_json(os.path.join(rdir, "04_draft.json"), {"draft": draft_obj})
        qa_cmd = ["--draft", os.path.join(rdir, "04_draft.json"),
                  "--facts", os.path.join(rdir, "02_facts.json"),
                  "--track", brief.get("track", "personal")]
        qa_cmd += ["--no-llm"] if getattr(args, "no_llm", False) else ["--auto-rewrite"]
        rc, qa = run_script("qa_gate.py", qa_cmd, 300)
        if qa.get("passed"):
            approve_spoken(rdir)
        # The external lane is a documented command path, so it passes the same gate:
        # platform QA alone does not close ticket 04 (§D3).
        ready, blockers = draft_gate(rdir, qa)
        mark(rdir, "draft", ready,
             ["04_draft.json written (external)", "qa passed=%s" % bool(qa.get("passed"))]
             + (["blocked: " + b for b in blockers[:3]] if blockers else []))
        return out({"ok": ready, "run_id": args.run_id, "external": True,
                    "draft": draft_obj, "qa": qa, "draft_blockers": blockers},
                   0 if ready else 1)
    hs = hooks.get("hooks") or []
    try:
        idx = int(args.hook)
        hook = hs[idx - 1]["hook"]
    except TypeError:
        return fail("pick a valid hook number from studio.py hooks")
    if args.note:
        brief.setdefault("alters", []).append(args.note[:300])
        write_json(os.path.join(rdir, "brief.json"), brief)
    rc, h = run_script("history.py", ["check", "--track", brief.get("track", "personal"),
                                      "--topic", (brief.get("idea") or "")[:80], "--hook", hook,
                                      "--run", args.run_id], 30)
    write_json(os.path.join(rdir, "history_check.json"), h)
    if h.get("blocked"):
        return out({"ok": False, "blocked": True, "reasons": h.get("reasons", [])}, 2)
    tier = args.tier or brief.get("model_tier") or "asap"
    rc, dr = run_script("writer.py", ["--mode", "draft", "--run-id", args.run_id,
                                      "--hook-index", str(idx), "--tier", tier], 720)
    if not dr.get("ok"):
        return fail("draft writer failed: " + str(dr.get("error", ""))[:300])
    qa_cmd = ["--draft", os.path.join(rdir, "04_draft.json"),
              "--facts", os.path.join(rdir, "02_facts.json"),
              "--track", brief.get("track", "personal")]
    qa_cmd += ["--no-llm"] if getattr(args, "no_llm", False) else ["--auto-rewrite"]
    rc, qa = run_script("qa_gate.py", qa_cmd, 300)
    wrap = read_json(os.path.join(rdir, "04_draft.json"), {}) or {}
    draft = wrap.get("draft", wrap) if isinstance(wrap, dict) else {}
    if qa.get("passed"):
        approve_spoken(rdir)
    ready, blockers = draft_gate(rdir, qa)
    mark(rdir, "draft", ready,
         ["04_draft.json hook %s" % idx, "qa passed=%s" % bool(qa.get("passed"))]
         + (["blocked: " + b for b in blockers[:3]] if blockers else []))
    return out({"ok": ready, "run_id": args.run_id, "hook": hook,
                "draft": draft, "qa": qa, "draft_blockers": blockers},
               0 if ready else 1)


def set_stage(rdir, stage, **extra):
    """Idempotent run stage marker so a crash is resumable, not repeated.

    One writer for stage.json, shared with run_layout.mark_stage: the marker and the
    ticket that owns it can no longer disagree (§D11)."""
    os.makedirs(rdir, exist_ok=True)
    return layout.set_stage(rdir, stage, "started", extra=extra)


def resolve_render_ratio(arg_ratio, brief, draft):
    fmt = str((draft or {}).get("format", (brief or {}).get("format", "single_card"))).lower()
    default = "9:16" if fmt == "short_video" else "1:1"
    ratio = arg_ratio or (brief or {}).get("ratio") or (draft or {}).get("ratio") or default
    return ratio if ratio in design_html.RATIO_DIMS else default


def cmd_render(args):
    rdir, brief, draft, hooks = load_run(args.run_id)
    preview = bool(getattr(args, "preview", False))
    # QA freshness is checked BEFORE any external-design copy/meta writes.
    import qa_gate as _qa
    try:
        ok_qa, qa = _qa.ensure_current_qa(rdir)
    except Exception as _e:
        return fail("QA stale check failed: " + str(_e)[:160], 2)
    if not ok_qa:
        errs = "; ".join(qa.get("failures") or [])
        if not qa.get("passed") and not qa.get("draft_hash"):
            return fail("QA has not passed; run studio.py draft again first", 2)
        return fail("QA is stale or failing for the current draft; run studio.py draft again first"
                    + ((" (" + errs[:160] + ")") if errs else ""), 2)
    fmt = str(draft.get("format", brief.get("format", "single_card"))).lower()
    ratio = resolve_render_ratio(args.ratio, brief, draft)
    set_stage(rdir, "render_started", preview=preview)
    # External design lane: a hand-written design.html from the chat model is used
    # as-is; render_carousel still enforces its QA and the PNG checks.
    ext_html = getattr(args, "external_design", "") or ""
    if ext_html:
        src = ext_html if os.path.isabs(ext_html) else os.path.join(os.getcwd(), ext_html)
        if not os.path.isfile(src):
            return fail("external design file not found: " + ext_html)
        shutil.copy2(src, os.path.join(rdir, "design.html"))
        # Mark meta so render_carousel/design_html does not regenerate over it:
        # design_html skips only when meta.signature matches sig_payload.
        try:
            import hashlib as _h, time as _t
            img_inputs = []
            _idir = os.path.join(rdir, "input")
            if os.path.isdir(_idir):
                for _fn in sorted(os.listdir(_idir)):
                    _fp = os.path.join(_idir, _fn)
                    if os.path.isfile(_fp):
                        img_inputs.append([_fn, os.path.getmtime(_fp)])
            _sig = _h.sha256(json.dumps({"brief": brief, "draft": draft, "ratio": ratio,
                                         "note": "", "images": img_inputs}, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]
            write_json(os.path.join(rdir, "design_meta.json"),
                       {"run_id": args.run_id, "signature": _sig, "ratio": ratio,
                        "external": True, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
            set_stage(rdir, "external_design", path=src)
        except Exception as _e:
            return fail("external design meta failed: " + str(_e)[:200], 1)

    track = brief.get("track") or "personal"
    files, tweets = [], []
    # Pictures: Google Flow is the default route and it is driven by the agent
    # (the google-flow skill), so the images are dropped into runs/<id>/input/
    # before render and nothing here calls a picture API.
    # Cloudflare Workers AI runs ONLY when the brief asks for it (--image), so a
    # standing deck never spends image credits by accident.
    img_brief = (brief.get("image_brief") or "").strip()
    if img_brief:
        import cloudflare_image as _cfi
        import hashlib as _hl
        _ih = _hl.sha256((img_brief + "|" + (brief.get("image_model") or "")).encode()).hexdigest()[:8]
        gen_name = "generated-%s.png" % _ih
        gen_path = os.path.join(rdir, "input", gen_name)
        if not os.path.isfile(gen_path):
            res = _cfi.generate(args.run_id, img_brief, out_name=gen_name, model=brief.get("image_model") or "")
            if not res.get("ok"):
                return fail("image generation failed: " + str(res.get("error", ""))[:300], 1)
            set_stage(rdir, "image_generated", image=res.get("path"))
    # External + image: inputs changed, refresh meta signature now (after image).
    if ext_html and img_brief:
        try:
            import hashlib as _h2
            _imgs = []
            _idir2 = os.path.join(rdir, "input")
            if os.path.isdir(_idir2):
                for _fn in sorted(os.listdir(_idir2)):
                    _fp = os.path.join(_idir2, _fn)
                    if os.path.isfile(_fp):
                        _imgs.append([_fn, os.path.getmtime(_fp)])
            _sig2 = _h2.sha256(json.dumps({"brief": brief, "draft": draft, "ratio": ratio,
                                           "note": "", "images": _imgs}, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]
            write_json(os.path.join(rdir, "design_meta.json"),
                       {"run_id": args.run_id, "signature": _sig2, "ratio": ratio,
                        "external": True, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
        except Exception:
            pass
    if fmt in ("carousel", "single_card", "carousel_1x1"):
        rc, res = run_script("render_carousel.py", ["--run-id", args.run_id, "--ratio", ratio], 900)
        files = [o["png"] for o in (res.get("outputs") or []) if os.path.isfile(o.get("png", ""))]
        failures = res.get("failures") or []
        if not res.get("ok") and not files:
            return fail("render failed: " + str(failures or res.get("error") or "")[:300], 1)
        if failures and files:
            # Partial render: surface the files but do NOT log approved/posted-made.
            mark(rdir, "render", False, ["partial render", "; ".join(str(f)[:120] for f in failures[:3])])
            return out({"ok": False, "partial": True, "preview": preview, "run_id": args.run_id,
                        "format": fmt, "hook": chosen_hook(draft, hooks, brief), "files": files,
                        "failures": failures, "history": {}}, 1)
    elif fmt == "short_video":
        rc, res = run_script("build_shorts_pack.py", ["--run-id", args.run_id, "--ratio", ratio], 300)
        if not res.get("ok"):
            return fail("shorts pack failed: " + str(res.get("validation_errors") or res.get("error") or "")[:300], 1)
        outdir = os.path.join(rdir, "shorts")
        files = [os.path.join(outdir, f) for f in sorted(os.listdir(outdir))] if os.path.isdir(outdir) else []
    elif fmt in ("x_post", "x-post", "x_thread", "x-thread", "thread"):
        tweets = draft.get("tweets") or [draft.get("hook", "")]
        # One run can produce both: if a design exists, render its slides too.
        if os.path.isfile(os.path.join(rdir, "design.html")) or brief.get("slides"):
            rc, res = run_script("render_carousel.py", ["--run-id", args.run_id, "--ratio", ratio], 900)
            files = [o["png"] for o in (res.get("outputs") or []) if os.path.isfile(o.get("png", ""))]
            failures = res.get("failures") or []
            if not res.get("ok") and not files:
                return fail("render failed: " + str(failures or res.get("error") or "")[:300], 1)
            if failures and files:
                mark(rdir, "render", False, ["partial render", "; ".join(str(f)[:120] for f in failures[:3])])
                return out({"ok": False, "partial": True, "run_id": args.run_id, "format": fmt,
                            "hook": chosen_hook(draft, hooks, brief), "files": files,
                            "tweets": tweets, "failures": failures, "history": {}}, 1)
    else:
        return fail("unknown format: " + fmt)
    hist = {} if preview else log_once(args.run_id, brief, draft, hooks, "approved")
    set_stage(rdir, "rendered", files=files, preview=preview)
    mark(rdir, "render", True, ["%d files" % len(files)] + [str(f) for f in files[:3]])
    cap_path = os.path.join(rdir, "08_caption.md")
    if os.path.isfile(cap_path) and os.path.getsize(cap_path) > 0:
        mark(rdir, "captions", True, ["08_caption.md %d bytes" % os.path.getsize(cap_path)])
    return out({"ok": True, "preview": preview, "run_id": args.run_id, "format": fmt, "hook": chosen_hook(draft, hooks, brief),
                "files": files, "tweets": tweets, "captions": captions(draft, track, brief),
                "history": hist})


def cmd_drop(args):
    rdir, brief, draft, hooks = load_run(args.run_id)
    hook = chosen_hook(draft, hooks, brief)
    track = brief.get("track") or "personal"
    slot = brief.get("slot", "")
    pillar = brief.get("pillar") or slot_row(track, slot).get("pillar", "")
    rc, res = run_script("history.py", [
        "log", "--track", track, "--slot", slot, "--pillar", pillar,
        "--angle", (brief.get("idea") or "")[:120], "--hook", hook,
        "--status", "rejected", "--reason", args.reason or f"dropped in chat {args.run_id}",
    ], 30)
    return out({"ok": bool(res.get("ok")), "run_id": args.run_id, "history": res})


def cmd_posted(args):
    rdir, brief, draft, hooks = load_run(args.run_id)
    set_stage(rdir, "posted_pending")
    hist = log_once(args.run_id, brief, draft, hooks, "posted")
    rc, backup = run_script("backup_and_clean.py", ["--run-id", args.run_id], 600)
    if backup.get("ok"):
        set_stage(rdir, "posted", backup_ok=True)
        mark(rdir, "delivery", True, ["posted and backed up", "backup: " + str(backup.get("path") or backup.get("ok"))[:160]])
    else:
        set_stage(rdir, "posted_pending", backup_ok=False, backup_error=str(backup.get("error", ""))[:200])
    return out({"ok": bool(hist.get("ok")) and bool(backup.get("ok")), "run_id": args.run_id,
                "history": hist, "backup": backup}, 0 if backup.get("ok") else 1)


def notify_once(msg, timeout=60):
    """Send a reminder and prove delivery from the lines THIS call appended.

    notify-done.sh always exits 0 for hook safety, so the exit code proves
    nothing, an older success line in notify.log would be a false positive, and
    so would any 200 appended by another process during the call. So every call
    carries its own ID: it is handed to the notifier in NOTIFY_ID, logged on the
    line with the channel, and only a line naming this ID, the content bot and
    http=200 counts as delivered. Returns (sent, warning).
    """
    notify = (os.environ.get("NOTIFY_DONE_SH")
              or os.path.expanduser("~/your-setup/scripts/checks/notify-done.sh"))
    log_path = os.environ.get("NOTIFY_LOG") or os.path.expanduser("~/.dsh/agent/notify.log")
    nid = "cs-" + uuid.uuid4().hex[:16]
    env = dict(os.environ); env["NOTIFY_BOT"] = "content"; env["NOTIFY_ID"] = nid
    try:
        before = os.path.getsize(log_path) if os.path.exists(log_path) else 0
        proc = subprocess.run(["bash", notify, msg], timeout=timeout, env=env,
                              capture_output=True, text=True)
        new = ""
        if os.path.exists(log_path):
            with open(log_path, "rb") as f:
                f.seek(before)
                new = f.read().decode(errors="replace")
        lines = [l for l in new.splitlines() if l.strip()]
        ok = [l for l in lines
              if ("id=" + nid) in l and "bot=TELEGRAM_CONTENT_BOT_TOKEN" in l
              and "http=200" in l]
        if ok:
            return True, ""
        why = lines[-1][:140] if lines else "no new notify.log line (exit %s)" % proc.returncode
        return False, "notify not delivered: " + why
    except Exception as e:
        return False, "notify failed: " + str(e)[:120]


def cmd_remind(args):
    row = slot_row(args.track, args.slot)
    if not row:
        return fail("unknown track/slot")
    suggestions = []
    warning = ""
    try:
        suggestions = get_suggestions(args.track, args.slot).get("suggestions") or []
    except Exception as e:
        warning = str(e)[:160]
    lines = [f"Posting soon: {args.track.title()} slot {args.slot} at {row.get('time', '?')} WAT ({row.get('pillar', '?')})."]
    if suggestions:
        lines.append("3 ideas:")
        lines.extend(f"{i}. {s}" for i, s in enumerate(suggestions, 1))
        lines.append("Pick 1, 2, 3 or your own idea in T3 Code.")
    else:
        lines.append("Ideas unavailable right now. Start your own idea in T3 Code.")
    msg = "\n".join(lines)
    if args.dry_run:
        return out({"ok": True, "sent": False, "message": msg, "suggestions": suggestions,
                    "warning": warning})
    # Content reminders MUST go to the content bot, never the formal/leads chat.
    # notify_once reads only the lines this call appends to notify.log.
    _sent, _warn = notify_once(msg)
    if _warn:
        warning = (warning + " " + _warn).strip()
    return out({"ok": _sent, "sent": _sent, "message": msg, "suggestions": suggestions,
                "warning": warning})


def cmd_prep(args):
    """Build today's digest (six pitches) without sending it. Door B sends."""
    day = now_wat().strftime("%Y%m%d")
    rid = day + "-prep"
    rdir = os.path.join(ROOT, "runs", rid)
    os.makedirs(os.path.join(rdir, "input"), exist_ok=True)
    if getattr(args, "no_llm", False):
        # No provider is called: the digest is the schedule, and a driving agent
        # writes the pitches itself with studio.py suggest --external-suggest.
        import state_lib
        return out({"ok": True, "run_id": rid, "external": True, "no_llm": True,
                    "digest_path": os.path.join(rdir, "digest.json"),
                    "digest": state_lib.build_digest(),
                    "next": "write pitches with: studio.py suggest <track> <slot> --external-suggest angles.json"})
    rc, res = run_script("writer.py", ["--mode", "pitches", "--run-id", rid], 600)
    digest_path = os.path.join(rdir, "digest.json")
    import state_lib
    text = state_lib.build_digest()
    return out({"ok": True, "run_id": rid, "digest_path": digest_path,
                "exists": os.path.exists(digest_path), "pitches": res, "digest": text})


def cmd_normalize(args):
    rdir = run_dir(args.run_id)
    res = layout.normalize(rdir)
    return out(res, 0 if res.get("ok") else 2)


def cmd_status(args):
    rdir = run_dir(args.run_id)
    paths = layout.canonical_paths(rdir)
    missing = [k for k, p in paths.items() if k != "out" and not os.path.exists(p)]
    import qa_gate
    layout.repair_stage(rdir)   # a marker left 'pending' by a crash is reconciled here
    return out({"ok": True, "run_id": args.run_id, "stage": layout.stage_of(rdir),
                "marker": layout.stage_status(rdir),
                "tickets": layout.ticket_states(rdir),
                "ticket_problems": layout.ticket_problems(rdir),
                "review_problems": qa_gate.review_problems(rdir), "missing": missing,
                "canonical": {k: os.path.relpath(v, ROOT) for k, v in paths.items()}})


def cmd_ticket(args):
    """A manual ticket update passes the same gate and moves the stage marker with it."""
    rdir = run_dir(args.run_id)
    res = layout.transition_ticket(rdir, args.name, args.status, args.evidence or [])
    return out(res, 0 if res.get("ok") else 2)


def cmd_review(args):
    """Record a reviewer's own verdict on a ticket. Only a PASS lets it close."""
    rdir = run_dir(args.run_id)
    res = layout.record_review(rdir, args.name, args.verdict, args.reviewer,
                              note=getattr(args, "note", "") or "")
    return out(res, 0 if res.get("ok") else 2)


def cmd_critic(args):
    """Persist a critic reply only if it is complete, explicit and PASS, bound to the
    script hash it reviewed (§D3). The same parser guards 05_critic.md on render."""
    import qa_gate
    rdir = run_dir(args.run_id)
    text = open(args.file, encoding="utf-8").read() if os.path.isfile(args.file) else args.file
    res = qa_gate.record_critic(rdir, text, reviewer=args.reviewer)
    return out(res, 0 if res.get("ok") else 2)


def cmd_factcheck(args):
    """A source-linked fact-check record for ticket 04, biblical claims included.
    Accepts a JSON list of claim rows, or an object with `claims` and the required
    per-sentence `dispositions` ledger."""
    import qa_gate
    rdir = run_dir(args.run_id)
    data = json.load(open(args.file, encoding="utf-8")) if os.path.isfile(args.file) \
        else json.loads(args.file)
    if isinstance(data, dict) and "claims" in data:
        claims = data.get("claims") or []
        dispositions = data.get("dispositions") or []
    else:
        claims, dispositions = data or [], []
    res = qa_gate.record_factcheck(rdir, claims, reviewer=args.reviewer,
                                   dispositions=dispositions)
    return out(res, 0 if res.get("ok") else 2)


def main():
    ap = argparse.ArgumentParser(description="Chat-first social content helper")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("new")
    p.add_argument("--track", required=True, choices=["personal", "trixel"])
    p.add_argument("--slot", required=True, choices=["1", "2", "3"])
    p.add_argument("--idea", required=True)
    p.add_argument("--format", default="single_card", choices=["single_card", "carousel", "x_post", "x_thread", "short_video"])
    p.add_argument("--visual", default="pure_html")
    p.add_argument("--count", default="auto")
    p.add_argument("--mood", default="auto")
    p.add_argument("--tier", default="asap", choices=["asap", "balanced", "flex"])
    p.add_argument("--model", default="", help="explicit model id for this run; overrides config/models.yaml")
    p.add_argument("--image", default="", help='opt-in picture brief, e.g. --image "warm photo of a phone on a table, morning light". Generates ONE picture at render through Cloudflare Workers AI; omit it and pictures come from Google Flow.')
    p.add_argument("--image-model", default="", help="Cloudflare model slug, e.g. @cf/black-forest-labs/flux-1-schnell (overrides config/models.yaml)")
    p.add_argument("--style", default="", help="free-form art direction/style/colour/font direction from the user")
    p.add_argument("--ratio", default="", choices=[""] + list(design_html.RATIO_DIMS.keys()), help="output ratio; empty = use brief ratio or 1:1")
    p.add_argument("--hashtags", default="", help="hashtags for TikTok/carousel captions, e.g. '#ai #faith'")
    p.add_argument("--resume", default="", help="resume this exact in-progress run id instead of creating one")
    p.set_defaults(fn=cmd_new)

    p = sub.add_parser("research")
    p.add_argument("run_id")
    p.add_argument("--topic", default="")
    p.set_defaults(fn=cmd_research)

    p = sub.add_parser("hooks")
    p.add_argument("run_id")
    p.add_argument("--count", type=int, default=3)
    p.add_argument("--note", default="")
    p.add_argument("--external-hooks", default="", help="JSON (or a path) of [{hook,label,why,keywords,facts}] written by the driving agent; skips the writer")
    p.set_defaults(fn=cmd_hooks)

    p = sub.add_parser("draft")
    p.add_argument("run_id")
    p.add_argument("--hook", default=None, type=int, help="which saved hook to expand (required unless --external-draft)")
    p.add_argument("--note", default="")
    p.add_argument("--tier", default="", choices=["", "asap", "balanced", "flex"])
    p.add_argument("--external-draft", default="", help="JSON draft written by the chat model; skips Sail")
    p.add_argument("--no-llm", action="store_true", help="never call a model in QA: report failures instead of rewriting")
    p.set_defaults(fn=cmd_draft)

    p = sub.add_parser("render")
    p.add_argument("run_id")
    p.add_argument("--ratio", default="", choices=[""] + list(design_html.RATIO_DIMS.keys()), help="empty = use brief ratio or 1:1")
    p.add_argument("--preview", action="store_true", help="render without logging approved")
    p.add_argument("--external-design", default="", help="path to a hand-written design.html; skips Sail")
    p.set_defaults(fn=cmd_render)

    p = sub.add_parser("drop")
    p.add_argument("run_id")
    p.add_argument("--reason", default="")
    p.set_defaults(fn=cmd_drop)

    p = sub.add_parser("posted")
    p.add_argument("run_id")
    p.set_defaults(fn=cmd_posted)

    p = sub.add_parser("normalize")
    p.add_argument("run_id")
    p.set_defaults(fn=cmd_normalize)

    p = sub.add_parser("status")
    p.add_argument("run_id")
    p.set_defaults(fn=cmd_status)

    p = sub.add_parser("ticket")
    p.add_argument("run_id")
    p.add_argument("name")
    p.add_argument("status", choices=["OPEN", "DONE", "BLOCKED"])
    p.add_argument("--evidence", action="append", default=[])
    p.set_defaults(fn=cmd_ticket)

    p = sub.add_parser("review")
    p.add_argument("run_id")
    p.add_argument("name")
    p.add_argument("verdict", choices=["PASS", "FAIL", "pass", "fail"])
    p.add_argument("--reviewer", required=True, help="who is judging this ticket")
    p.add_argument("--note", default="")
    p.set_defaults(fn=cmd_review)

    p = sub.add_parser("critic")
    p.add_argument("run_id")
    p.add_argument("--file", required=True, help="critic reply text (or a path to it)")
    p.add_argument("--reviewer", default="critic")
    p.set_defaults(fn=cmd_critic)

    p = sub.add_parser("factcheck")
    p.add_argument("run_id")
    p.add_argument("--file", required=True, help="JSON claims [{claim, source_url}] or a path")
    p.add_argument("--reviewer", default="factcheck")
    p.set_defaults(fn=cmd_factcheck)

    p = sub.add_parser("suggest")
    p.add_argument("track", choices=["personal", "trixel"])
    p.add_argument("slot", choices=["1", "2", "3"])
    p.add_argument("--refresh", action="store_true")
    p.add_argument("--external-suggest", default="", help="JSON (or a path) of 3 angles written by the driving agent; skips the writer")
    p.set_defaults(fn=cmd_suggest)

    p = sub.add_parser("prep")
    p.add_argument("--no-llm", action="store_true", help="do not call a model for the pitches; returns the schedule digest")
    p.set_defaults(fn=cmd_prep)

    p = sub.add_parser("remind")
    p.add_argument("track", choices=["personal", "trixel"])
    p.add_argument("slot", choices=["1", "2", "3"])
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_remind)

    a = ap.parse_args()
    try:
        return a.fn(a)
    except Exception as e:
        return fail(str(e)[:300])


if __name__ == "__main__":
    sys.exit(main())
