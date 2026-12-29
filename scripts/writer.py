#!/usr/bin/env python3
"""writer.py - cache-friendly Sail proxy writer (pitches / hooks / draft).

Usage:
  writer.py --mode pitches [--run-id YYYYMMDD-prep]
  writer.py --mode hooks   --run-id ID [--exclude 03_hooks.json] [--note "..."]
  writer.py --mode draft   --run-id ID --hook-index 1|2|3

Uses sail-proxy at 127.0.0.1:4141; routes come from config/models.yaml (default
asap tier), with a legacy tier alias for asap/balanced/flex. Logs usage to
runs/<id>/usage.json.
Exit 0 ok, 1 error.
"""
import argparse, json, os, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# Model routes come from config/models.yaml via router.resolve(task, track).
# `tier` is kept as a legacy alias: asap/balanced/flex map to the sail model ids.
import router as _router  # noqa: E402

TIER_ALIAS = {
    "asap": "deepseek-v4.1-flash-asap",
    "balanced": "deepseek-v4.1-flash-balanced",
    "flex": "deepseek-v4.1-flash-flex",
}


def _route(task="draft", track=None, tier=None, model=None):
    """Resolve the model route for a task.

    config/models.yaml is the source of truth: whatever model and base_url are
    written there is what gets called. The legacy tier argument only matters when
    the config row has no model of its own, so an old caller cannot silently
    override a provider you plugged in.
    """
    r = _router.resolve(task, track=track, model=model)
    if not model and not r.get("model") and tier in TIER_ALIAS:
        r = dict(r)
        r["model"] = TIER_ALIAS[tier]
    base = r.get("base_url") or ""
    return base.rstrip("/") + "/chat/completions", r.get("model"), r.get("effort"), r.get("api_key_env", "")


def _ladder(task, tier, model):
    """Every route to try, in order: the named model, else the row's `chain`, else the row.

    The chain is written in config/models.yaml, so removing a provider is a YAML
    line, never a Python edit. A provider with no key configured is skipped.
    """
    r = _router.resolve(task, model=model) if model else _router.resolve(task)
    routes = []
    if model:
        routes.append(r)
    else:
        for entry in (r.get("chain") or []):
            try:
                routes.append(_router.resolve(task, model=entry))
            except Exception:
                continue
        # The task row is the head of its own chain, so appending it blindly made
        # the last attempt a retry of the first route (5 tries for a 4-route
        # chain). Append it only when it is not already in the ladder.
        seen = {(x.get("model"), x.get("base_url")) for x in routes}
        if (r.get("model"), r.get("base_url")) not in seen:
            routes.append(r)
    out = []
    for row in routes:
        base = (row.get("base_url") or "").rstrip("/")
        if not base or not row.get("model"):
            continue
        out.append((base + "/chat/completions", row.get("model"), row.get("effort"), row.get("api_key_env", "")))
    return out

SHARED_RULES = """You write short-form content for Franklin. Non-negotiable style:
Kallaway's 6 storytelling rules: (1) every beat connects with BUT or THEREFORE, never "and then"; (2) zig-zag rhythm between tension and relief; (3) friend-to-friend plain tone; (4) destination-first clarity — say the point early; (5) Storylens: concrete scene or image, not abstraction; (6) 0-3s open loop that earns the next line.
Use max 1-2 spotlight stats, plain analogies, no jargon. Hard banlist (case-insensitive): "Here's what nobody tells you", Unlock, Empower, Seamless, Elevate, Supercharge, Revolutionise, "In today's fast-paced world", "Whether you're X or Y", "It's not X, it's Y", "thread 🧵", engagement bait (like/comment YES/follow for more/tag a friend), more than 1 em-dash per tweet/card.
X hygiene: <=280 weighted chars per tweet, 0 links, 0 hashtags. TikTok SEO: tri-layer keyword in caption + on-screen + spoken script.
Return ONLY valid JSON matching the schema requested. No markdown fences, no commentary."""

SYSTEM_PREFIX = {
    "personal": SHARED_RULES + """
TRACK=personal (@thefranklinseb, X + TikTok, WAT). Mission: relatable hooks first, Christ-centered truth, plain analogies. Voice: warm, direct, grounded; never preachy or churchy. Never shame the reader. Original quote or Bible verse when asked; quote accurately, no fake attributions.""",
    "trixel": SHARED_RULES + """
TRACK=trixel (Trixel Technologies, separate business account, WAT). Voice: honest, practical, plain-English engineer explaining scope and value; zero hype. Never promise: business email, cybersecurity audits, pentests, malware/security monitoring, WhatsApp AI/API bots, advanced SEO campaigns, guaranteed ranking or first page, unlimited hosting/revisions/maintenance/development, standalone consultation. Prices and inclusions must match the provided catalog service exactly; if custom, say custom quote. Use brand/style colors from the supplied brief or catalog when provided; never force a fixed palette when the brief does not ask for one.""",
}

REWRITE_SYSTEM = SHARED_RULES + """
You are the QA rewrite pass. The draft failed deterministic lint/platform checks. Fix every listed failure exactly while keeping the same format and JSON schema. Do not add new claims, stats, or quotes that are absent from the supplied facts. Return ONLY the corrected JSON."""

BANLIST_HINT = "Banlist enforced by QA; no banned opener or slop phrasing."


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    import threading as _th
    tmp = "%s.tmp.%d.%d" % (path, os.getpid(), _th.get_ident())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def parse_json_text(text):
    t = (text or "").strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        if t.rstrip().endswith("```"):
            t = t.rstrip()[:-3]
    try:
        return json.loads(t)
    except Exception:
        s, e = t.find("{"), t.rfind("}")
        if s >= 0 and e > s:
            return json.loads(t[s:e + 1])
        raise


def extract_usage(resp):
    u = resp.get("usage") or {}
    details = u.get("prompt_tokens_details") or u.get("input_tokens_details") or {}
    cached = details.get("cached_tokens", u.get("cached_tokens", 0)) or 0
    return {
        "prompt_tokens": u.get("prompt_tokens", u.get("input_tokens", 0)) or 0,
        "completion_tokens": u.get("completion_tokens", u.get("output_tokens", 0)) or 0,
        "total_tokens": u.get("total_tokens", 0) or 0,
        "cached_tokens": cached,
    }


def call_sail(system, user, tier="flex", mode="call", run_id="", timeout=600, temperature=0.5, max_tokens=2500, reasoning_effort=None, model=None):
    task = {"draft": "draft", "hooks": "hooks", "pitches": "pitches",
            "design_html": "design", "design_html_repair": "design",
            "chat": "chat", "intent": "intent", "qa_rewrite": "qa_rewrite",
            "suggest": "suggest", "prep": "pitches"}.get(mode, mode)
    routes = _ladder(task, tier, model)
    if not routes:
        raise RuntimeError("no model route in config/models.yaml for task=%r" % task)
    url, model, effort, key_env = routes[0]
    body = {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    t0 = time.time()
    resp = None
    tried = []
    # Walk the ladder: a dead or unpaid provider is skipped, the next one answers.
    # Only the last route's failure is raised, after every route was tried once.
    tried = []
    for idx, (url, model, effort, key_env) in enumerate(routes):
        headers = {"Content-Type": "application/json"}
        if key_env:
            try:
                from state_lib import env as _env
                _k = _env(key_env) or ""
            except Exception:
                _k = os.environ.get(key_env) or ""
            if not _k:
                tried.append(model + " (no key)")
                continue
            headers["Authorization"] = "Bearer " + _k
        eff = reasoning_effort or effort
        if eff:
            body["reasoning_effort"] = eff
        else:
            body.pop("reasoning_effort", None)
        body["model"] = model
        payload = json.dumps(body).encode()
        last_route_error = None
        for attempt in range(2):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=payload, headers=headers, method="POST"),
                                            timeout=timeout) as r:
                    resp = json.loads(r.read().decode())
                break
            except urllib.error.HTTPError as e:
                last_route_error = e
                # 401/402/403/404 = this route is unusable, move down the ladder now.
                if e.code in (401, 402, 403, 404):
                    break
                if e.code in (429, 502, 503, 504) and attempt == 0:
                    time.sleep(3)
                    continue
                break
            except urllib.error.URLError as e:
                last_route_error = e
                if attempt == 0:
                    time.sleep(2)
                    continue
                break
        if resp is not None:
            answered = ((resp.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
            if answered.strip():
                break
            # an empty reply is not an answer: move down the ladder
            tried.append(model + " (empty)")
            resp = None
        tried.append(model + (" (" + str(getattr(last_route_error, "code", "error")) + ")"))
    if resp is None:
        raise RuntimeError("every route failed: " + ", ".join(tried))
    ms = int((time.time() - t0) * 1000)
    content = ((resp.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    usage = extract_usage(resp)
    entry = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "mode": mode, "tier": tier,
             "model": model, "latency_ms": ms, **usage}
    if tried:
        entry["skipped"] = tried
    if run_id:
        up = os.path.join(ROOT, "runs", run_id, "usage.json")
        prev = read_json(up, [])
        if not isinstance(prev, list):
            prev = []
        prev.append(entry)
        write_json(up, prev)
    return content, entry


def collect_facts(facts):
    items = []
    if not isinstance(facts, dict):
        return items
    exa = facts.get("exa") or {}
    for bucket in ("keywords", "news", "quotes"):
        for it in exa.get(bucket) or []:
            if isinstance(it, dict) and it.get("url"):
                items.append({"title": it.get("title", "")[:120], "url": it.get("url", ""),
                              "date": it.get("date", "") or it.get("publishedDate", ""),
                              "snippet": (it.get("snippet") or "")[:220]})
    # dedupe by url
    seen, out = set(), []
    for it in items:
        if it["url"] not in seen:
            seen.add(it["url"])
            out.append(it)
    return out[:8]


def history_summary(track):
    path = os.path.join(ROOT, "state", track, "history.jsonl")
    rows = []
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            try:
                rows.append(json.loads(line))
            except Exception:
                pass
    recent = rows[-80:]
    recent_hooks = [{"date": r.get("date", "")[:10], "hook": r.get("hook", ""), "status": r.get("status")}
                    for r in recent if r.get("hook")][-20:]
    rejected = [{"date": r.get("date", "")[:10], "angle": r.get("angle", ""), "reason": r.get("reason", "")}
                for r in recent if r.get("status") == "rejected"][-15:]
    remix = [{"angle": r.get("angle", ""), "hook": r.get("hook", ""), "metrics": r.get("metrics")}
             for r in rows if r.get("status") == "remix"][-10:]
    return {"recent_hooks": recent_hooks, "rejected_angles": rejected, "remix_winners": remix}


def load_brief(run_dir):
    b = read_json(os.path.join(run_dir, "brief.json"))
    if b:
        return b
    return read_json(os.path.join(ROOT, "state", "brief.json"), {}) or {}


def run_pitches(run_id):
    from state_lib import load_schedule, load_slots
    sched = load_schedule()
    slots = load_slots()
    day = datetime.now(timezone.utc).timestamp()
    from datetime import timedelta
    wat = datetime.now(timezone(timedelta(hours=1)))
    weekday = wat.strftime("%a")
    rows = []
    for track in ("personal", "trixel"):
        for i, sk in enumerate(("slot_1", "slot_2", "slot_3")):
            s = sched.get(track, {}).get(sk, {})
            pillar = s.get("by_weekday", {}).get(weekday) if s.get("by_weekday") else s.get("pillar", "")
            rows.append({"track": track, "slot": str(i + 1), "time": slots[track][i], "pillar": pillar})
    hist = {"personal": history_summary("personal"), "trixel": history_summary("trixel")}
    tail = {
        "task": "pitches",
        "date_wat": wat.strftime("%Y-%m-%d"),
        "weekday": weekday,
        "slots": rows,
        "history": hist,
        "schema": {"slots": [{"track": "personal|trixel", "slot": "1|2|3", "pitch": "one concise line, <=70 words, specific angle"}]},
        "rules": ["one pitch per slot, matching its pillar", "never repeat recent exact hooks or rejected angles", "tag a pitch [remix] only when inspired by a remix_winners entry", "vary angles across the 6 slots"],
    }
    # Use both static prefixes? Single call needs one system; include shared personal+trixel guidance
    system = SYSTEM_PREFIX["personal"].replace("TRACK=personal", "TRACK=MIXED (personal+trixel)") + "\n" + SYSTEM_PREFIX["trixel"]
    content, usage = call_sail(system, json.dumps(tail, ensure_ascii=False), tier="asap", mode="pitches", run_id=run_id)
    data = parse_json_text(content)
    out = {"run_id": run_id, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "slots": data.get("slots", []), "usage": usage}
    path = os.path.join(ROOT, "runs", run_id, "digest.json")
    write_json(path, out)
    print(json.dumps({"ok": True, "output": path, "count": len(out["slots"]), "usage": usage}))
    return 0


def run_hooks(run_id, exclude=None, note="", count=3):
    rdir = os.path.join(ROOT, "runs", run_id)
    brief = load_brief(rdir)
    facts = read_json(os.path.join(rdir, "02_facts.json"), {}) or {}
    fact_items = collect_facts(facts)
    track = brief.get("track", "personal")
    sys_prefix = SYSTEM_PREFIX.get(track, SYSTEM_PREFIX["personal"])
    hist = read_json(os.path.join(rdir, "history_check.json")) or history_summary(track)
    tail = {
        "task": "hooks",
        "track": track,
        "topic": (brief.get("idea") or brief.get("repo_seed") or "")[:500],
        "format": brief.get("format", "single_card"),
        "visual": brief.get("visual", "auto"),
        "facts": fact_items,
        "history": hist,
        "hook_count": count, "schema": {"hooks": [{"index": 1, "label": "Contrast/Conflict|Named News/Quote|Relatable Curiosity|other", "hook": "scroll-stopping opener <=25 words", "why": "1-line why it works", "keywords": ["3-5 search keywords"], "facts": [{"claim": "short fact", "url": "exact url from facts", "date": "exact date from facts"}]}]},
        "rules": [f"exactly {count} genuinely distinct hooks — different structure, not reworded", "each hook uses 1-2 verified facts max, copied from facts list with exact url+date; omit facts if none fit", "no banned phrases", "keywords aimed at real search queries"],
    }
    if exclude:
        ex = read_json(exclude)
        if ex:
            tail["avoid_hooks"] = [h.get("hook") for h in ex.get("hooks", [])]
    if note:
        tail["user_note"] = note[:300]
    tier = brief.get("model_tier") or "asap"
    content, usage = call_sail(sys_prefix, json.dumps(tail, ensure_ascii=False), tier=tier,
                               mode="hooks", run_id=run_id, model=brief.get("model") or None)
    data = parse_json_text(content)
    hooks = data.get("hooks")
    if not isinstance(hooks, list):
        raise ValueError("hooks JSON missing list")
    hooks = hooks[:count]
    # ground-check fact citations against real facts
    real = {f["url"] for f in fact_items}
    for h in hooks:
        good = []
        for f in h.get("facts") or []:
            if isinstance(f, dict) and f.get("url") in real and f.get("date"):
                good.append(f)
        h["facts"] = good[:2]
    for i, h in enumerate(hooks, 1):
        h["index"] = i
    out = {"run_id": run_id, "track": track, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "hooks": hooks, "usage": usage}
    path = os.path.join(rdir, "03_hooks.json")
    write_json(path, out)
    print(json.dumps({"ok": True, "output": path, "count": len(hooks), "usage": usage}))
    return 0


def draft_instructions(fmt, visual):
    common = "Return valid JSON only. Hook is the chosen opener; expand it faithfully. Do not restate the schema. Write complete connected sentences that explain the thought and flow into the next line. Never clipped fragments or taglines. No em dashes."
    if fmt in ("x_post", "x-post"):
        return common + ' Schema: {"format":"x_post","tweets":["one complete X post <=280 weighted chars, connected sentences, 0 links, 0 hashtags"]}'
    if fmt in ("x_thread", "x-thread", "thread"):
        return common + ' Schema: {"format":"x_thread","tweets":["tweet 1","tweet 2","tweet 3","tweet 4"]} — as many tweets as the idea needs (no fixed count), each <=280 weighted chars, complete connected sentences, 0 links, 0 hashtags.'
    if fmt in ("short_video", "short-video", "shorts"):
        return common + (' Schema: {"format":"short_video","script":"spoken script: choose length from the brief or the story (no fixed template length), kallaway zig-zag",'
                         '"caption":"TikTok caption <=220 chars with tri-layer search keyword","search_keywords":["3-5 phrases"],'
                         '"hashtags":["3-5 accurate topic hashtags"],'
                         '"tts_style":{"style":"one short delivery style block","text":"verbatim spoken text with emotional punctuation: exclamation marks for emphasis, question marks, commas or ellipses for pauses, CAPITALISED stressed words, no SSML or timestamps"},'
                         '"tts_assemblyai":{"text":"same verbatim script, zero tags"},'
                         '"scenes":[{"scene":1,"visual":"image or clip direction","on_screen":"optional overlay only if requested","duration_s":3.0}]} — as many scenes as the script needs; duration_s must be a number in seconds (never a text instruction); every scene must carry a visual and timing direction.')
    if fmt in ("carousel", "carousel_1x1", "1x1"):
        return common + (' Schema: {"format":"carousel","hashtags":["3-5 accurate topic hashtags"],"slides":[{"headline":"short 3-8 words","subline":"one complete sentence under 25 words",'
                         '"image_prompt":"detailed visual prompt for the subject: state the ratio requested in the brief (or the natural ratio for this format if no ratio is given), setting, light direction, mood, composition, and the ANIMATION ANCHORS (where moving objects sit and which way they move) plus calm caption space",'
                         '"visual_mode":"auto or the requested visual from the brief; no fixed palette"}]} — choose the number of slides dynamically from the topic and story; the brief may set an exact count or range, never assume a fixed template number. Each slide visually distinct: NO repetitive numbered 01/08 template, vary composition, alternate image/text focus, no cookie-cutter layout.')
    return common + (' Schema: {"format":"single_card","slides":[{"headline":"quote/verse <=20 words","subline":"optional reflection 7-14 words",'
                     '"image_prompt":"text-free visual prompt reserving calm negative space; state ratio, light and composition" or "","visual_mode":"auto or the requested visual from the brief; no fixed palette"}]} — exactly 1 slide.')


def run_draft(run_id, hook_index, tier="asap"):
    rdir = os.path.join(ROOT, "runs", run_id)
    brief = load_brief(rdir)
    facts = read_json(os.path.join(rdir, "02_facts.json"), {}) or {}
    fact_items = collect_facts(facts)
    hooks_data = read_json(os.path.join(rdir, "03_hooks.json"), {}) or {}
    hooks = hooks_data.get("hooks") or []
    if hook_index < 1 or hook_index > len(hooks):
        raise ValueError("invalid hook index")
    hook = hooks[hook_index - 1]
    track = brief.get("track", "personal")
    fmt = brief.get("format", "single_card")
    visual = brief.get("visual", "auto")
    sys_prefix = SYSTEM_PREFIX.get(track, SYSTEM_PREFIX["personal"])
    if fmt in ("short_video", "short-video", "shorts"):
        sys_prefix += "\nFormat-specific: short video for TikTok; script length chosen from the brief or the story (no fixed template length); tri-layer SEO keyword."
    elif fmt in ("carousel", "single_card", "carousel_1x1"):
        sc = brief.get("slide_count")
        sc_note = f" The brief sets exactly {sc} slides - obey it." if sc else ""
        sys_prefix += "\nFormat-specific: storyboard slides; number of slides is dynamic from the story/brief (no fixed template count); every slide looks visually distinct, no numbered cookie-cutter template; image prompts are text-free, include ratio/light/ANIMATION ANCHORS and reserve calm negative space; never force a fixed palette." + sc_note
    tail = {
        "task": "draft",
        "track": track,
        "format": fmt,
        "visual": visual,
        "custom_style": brief.get("custom_style", ""),
        "idea": (brief.get("idea") or "")[:500],
        "chosen_hook": hook,
        "hook_index": hook_index,
        "facts": fact_items,
        "schema_note": draft_instructions(fmt, visual),
        "hashtags_from_brief": brief.get("hashtags") or "",
        "ratio_from_brief": brief.get("ratio") or "",
        "style_from_brief": brief.get("custom_style") or "",
    }
    if brief.get("slide_count"):
        tail["slide_count"] = brief["slide_count"]
    if brief.get("repo_seed"):
        tail["repo_seed"] = brief["repo_seed"]
    if brief.get("alters"):
        tail["alters"] = brief["alters"][-5:]
    content, usage = call_sail(sys_prefix, json.dumps(tail, ensure_ascii=False), tier=tier, mode="draft", run_id=run_id, max_tokens=4000, model=brief.get("model") or None)
    data = parse_json_text(content)
    data["track"] = track
    data["hook"] = hook.get("hook", "")
    data["hook_index"] = hook_index
    data["visual_mode"] = visual
    data.setdefault("format", fmt)
    out = {"run_id": run_id, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "draft": data, "usage": usage}
    path = os.path.join(rdir, "04_draft.json")
    write_json(path, out)
    print(json.dumps({"ok": True, "output": path, "format": data.get("format"), "usage": usage}))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True, choices=["pitches", "hooks", "draft"])
    ap.add_argument("--run-id", default="")
    ap.add_argument("--hook-index", type=int, default=0)
    ap.add_argument("--exclude", default="")
    ap.add_argument("--note", default="")
    ap.add_argument("--tier", default="asap", choices=["flex", "balanced", "asap"])
    ap.add_argument("--count", type=int, default=3)
    a = ap.parse_args()
    try:
        if a.mode == "pitches":
            rid = a.run_id or datetime.now(timezone.utc).strftime("%Y%m%d") + "-prep"
            return run_pitches(rid)
        if not a.run_id:
            raise ValueError("--run-id required")
        if a.mode == "hooks":
            return run_hooks(a.run_id, a.exclude or None, a.note, max(1, min(8, a.count)))
        return run_draft(a.run_id, a.hook_index, a.tier)
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)[:300]}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
