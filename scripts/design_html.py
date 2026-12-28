#!/usr/bin/env python3
"""design_html.py - generate bespoke flyer-carousel HTML for one run via Sail.

Usage: design_html.py --run-id ID [--ratio {1:1,4:5,3:4,9:16,16:9,5:4}] [--note "extra direction"]
Writes runs/<id>/design.html + design_meta.json; logs usage to usage.json.
Exit 0 ok, 1 error.
"""
import argparse, hashlib, json, os, re, sys, time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import writer

RATIO_DIMS = {
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
    "3:4": (1080, 1440),
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "5:4": (1350, 1080),
}

DESIGN_SYSTEM = """You are a senior editorial art director who hand-builds bespoke social carousel HTML/CSS for Franklin. Your benchmark is the XAMEN and SCREEN TIME decks: each post feels designed for its own subject, with confident typography, real composition, inline SVG illustration, stickers/pills, offset ink shadows, halftone dots, selective color highlights and clean breathing room. NEVER output generic templates.

Return ONE complete self-contained HTML document. Output ONLY HTML (no markdown fences, no explanation). Use local fonts already installed; choose the typography that fits this subject, mood and optional custom_style — do not default to one house font. Do not load remote fonts or remote images.

STRUCTURE (must match exactly):
- Every slide is a root child: `<div class="slide" id="s1" data-name="hook">...</div>` with exact inline CSS width/height `Wpx` x `Hpx`, position:relative, overflow:hidden.
- Put all CSS in one `<style>` in head. No JS required. No toolbar, buttons, gallery grid or export UI.
- body margin:0; background:#111.
- All text and graphics positioned INSIDE .slide with absolute pixel coordinates or flex/grid INSIDE that fixed box. No vw/vh font sizes. Minimum body text 24px; safe margin >=64px from every edge. Text must never overlap other text, faces, product or be cut off.
- One visual world per deck: same palette/type/texture across slides, but VARY composition on every slide (alternate left/right/center/split/editorial/quote layouts; never repeat one card layout on every frame).

ART DIRECTION PROCESS (do this before writing layout CSS):
1. Name one visual concept/metaphor rooted in the subject (not "clean editorial cards"). Build the deck around that idea.
2. Define a compact token system inside the CSS: 4-6 named hex colours with roles, 1-2 local typefaces with roles and a clear scale, spacing rhythm, shape language and layout principles. If custom_style or color_mood is supplied, obey it; never fall back to a fixed house palette.
3. Reject generic AI design defaults: no cream+terracotta default, no black+single neon default, no purple-blue gradient, no identical 3-up card grid, no pill rows with middot metadata, no random eyebrow labels on every slide, no gradients/glows as decoration, no stock icon cards, no repeated card frame on every slide.
4. Go for poster-grade / editorial-impact visuals that match the subject: huge cropped or stacked display type, mixed-media collage (cut-out paper shapes, tape strips, stickers, halftone/dot fields, risograph/print grain, offset ink shadows), one bespoke inline-SVG illustration or symbolic object per deck that carries the idea (not random icons), dramatic scale contrast, asymmetry, generous breathing room around one anchor. Every slide must feel like a designed poster, not a text box.
5. Vary composition across slides: use at least five different layout archetypes across a deck (giant full-bleed word, split panel, circular focal object with surrounding type, winding path/diagram, overlapping paper stack, giant numeral field, quote slab, object-plus-caption). Never repeat the same skeleton two slides in a row.
6. One clear visual anchor and one reading path per slide; fill at least the lower two-thirds with composition (layout QA rejects empty bottom 35%), keep text off faces/objects, and keep every slide legible at phone size.

CRAFT RULES:
- Every deck has bespoke art direction matching the subject, emotion, requested color_mood / custom_style, and supplied brief. There is NO default palette or font stack: derive colours, type and texture from the subject and brief. If the brief leaves the mood auto, choose a fresh direction and state it in the design; never fall back to a fixed house look.
- Typography: choose local fonts that fit the subject and tone (display + body with clear hierarchy). Use sentence case or deliberate poster caps; selective colour on 1-2 key words; let type be a visual element (cropped, stacked, outlined, repeated as texture) rather than a neutral text box. Tilted sticker/pill rotated 1-4 degrees where fitting. Halftone dots, print grain and paper texture only when they fit the material.
- Include one or more bespoke inline SVG scenes/objects per slide or across the deck that illustrate the actual copy; avoid generic stock icons and emoji.
- Include 1-3 crisp inline SVG spot illustrations/icons or geometric motifs per deck (e.g., phone, envelope, browser window, question mark, heart, arrow, coins, checklist) so no-photo slides still feel art-directed. Inline SVG only, positioned inside a wrapper div. Keep SVGs minimal and geometrically crisp: clean shapes, consistent stroke widths, no tangled/overlapping strokes, and never let SVG strokes or shapes overlap text.
- SVG DIAGRAM CRAFT: an illustration must read instantly as the exact thing it names, built from separate named primitives (a hand = palm + four fingers + thumb; a bird = folded triangles; a phone = body + screen + cards). NEVER draw a hand, bird, body or face as one closed blob path. Every arrow starts at one visible shape and ends on another visible shape — never point an arrow at empty space. Every standing object rests on its surface (object bottom equals surface top; no floating). Every card/pill/sticker inside an SVG must contain at least two detail marks (icon, text bars, fold line) — blank rectangles are forbidden. Nothing may be clipped by a slide edge. Never let SVG shapes paint over text.
- ZERO hardcoded grid-line backgrounds. ZERO awkward horizontal gradient band seams. ZERO solid flat blocks overlapping or cutting through text/cards. Do not repeat the same box/card style every slide.
- Slide 1 of a multi-slide carousel includes a small tilted pill "SWIPE →" (creative, quiet, near bottom edge, with a small SVG arrow). Single cards MUST omit all swipe cues and pointing arrows (no arrow icon, no "Swipe", no pointing hand/shape).
- Never repeat the exact same phrase in both the body text and a badge/kicker/pill on the same slide; badge/pill text must add context or a short label, not duplicate the headline/body.
- Final slide carries a clear next step/CTA crafted into the composition.
- Brand: personal track -> a small `@thefranklinseb` on the last slide or single card only. Trixel track -> a small `@trixeltech` in a corner or a tiny clean logo badge; NEVER write `TRIXEL.TECH`, never print 'TrixelTech' next to a logo. Keep branding tiny and consistent. Never draw icon chrome that belongs to a social app (no bookmark, save glyph, barcode or rounded URL pill): a hard-wired save mark reads as a stock template and is banned for every track (Franklin, 2026-12-27).
- Stickman mode: the supplied stickman image has a near-black background (RGB ~9,12,13). If you use it, use `<img src="file://<this repo>/assets/personal/stickman-ref.png">` (the repo path is `assets/personal/stickman-ref.png`) with CSS mask-image / -webkit-mask-image radial-gradient feathering the edges to transparent, blend it into a matching dark scene/panel or soft vignette, and NEVER leave a visible rectangular seam or box around it. If the deck is light/warm, either design a matching dark cinematic zone behind it with feathered mask or skip the image and use SVG; do not paste a black rectangle on cream.
- Dropped input photos: if image paths are supplied, use `<div style="background-image:url('file://...');background-size:cover;background-position:center"></div>` for cover crops, never stretched img.
- Follow the requested slide count exactly when a number/range is given; when the count is auto, honor the draft's slides (the story decides the number — do not force a fixed template count). Keep total HTML concise enough to finish completely; never cut off mid-tag.
- Accessibility: strong contrast (>=4.5:1 body, >=3:1 large display), generous empty space, readable hierarchy. NEVER use the same or near-identical colour for text and its background/layer; check every text block against the colour directly behind it before finishing.
- All quotes/claims must come from the supplied draft/facts; do not invent stats, prices or services. Trixel scope language must match supplied catalog info; never offer excluded services.
- SELF-CHECK BEFORE RETURNING: for each SVG diagram write one mental audit line — subject, its separate parts, what it sits on, and confirm its bounding box does not cover any text box. Fix any diagram that fails before outputting.
- CONCISE BUDGET: keep total HTML within the html_budget_kb supplied in the JSON payload (default 12KB), compact CSS, reuse classes, no comments, no JS, no base64 images, minimal repeated markup. Every slide and the document MUST be fully closed (</div></div></html>) within the token budget."""


DESIGN_CRITIC_SYSTEM = """You are a code-only design critic for Franklin's social carousels. You see ONLY the HTML/CSS/SVG source, never rendered images. Judge two things: (1) DIAGRAM CORRECTNESS — does each inline SVG show the exact object it claims, built from complete separate parts, fully inside the slide, seated/connected correctly (arrows link two visible shapes, objects rest on surfaces, no closed blob pretending to be anatomy, no blank cards)? (2) VISUAL APPEAL — is the composition poster-grade and exciting: strong focal anchor, clear hierarchy, dramatic scale contrast, confident colour roles and contrast, fresh layout variety, no off-palette text on its own background, no lifeless text-box slides? Be specific and reference slide ids. Return ONLY JSON: {"verdict":"ready"|"fix","diagram_issues":["..."],"appeal_issues":["..."],"fixes":["..."]}."""


def _parse_critic_json(text):
    try:
        m = re.search(r"\{.*\}", text or "", re.S)
        if m:
            return json.loads(m.group(0))
    except Exception:
        pass
    return None


def critique_design(run_id, html_text, context, tier=None, model=None, max_tokens=16000):
    """Code-only critic between generation and render: diagram correctness + appeal.

    Returns (html_text, critic_record). On any model/parse failure the original
    HTML is kept and the failure is recorded, never raised.
    """
    record = {"ran": False}
    try:
        payload = {"task": "design_critique", "run_id": run_id,
                   "context": context, "html": html_text}
        out, _u = writer.call_sail(DESIGN_CRITIC_SYSTEM, json.dumps(payload, ensure_ascii=False),
                                   tier=tier, mode="design_critic", run_id=run_id,
                                   timeout=240, temperature=0.2, max_tokens=1800,
                                   reasoning_effort="none", model=model)
        verdict = _parse_critic_json(out)
        if not verdict:
            record.update({"ran": True, "parsed": False, "raw": (out or "")[:400]})
            return html_text, record
        record.update({"ran": True, "parsed": True, "verdict": verdict.get("verdict"),
                       "diagram_issues": verdict.get("diagram_issues") or [],
                       "appeal_issues": verdict.get("appeal_issues") or []})
        fixes = verdict.get("fixes") or []
        if verdict.get("verdict") != "fix" or not (fixes or record["diagram_issues"] or record["appeal_issues"]):
            return html_text, record
        repair_payload = {"task": "critic_repair", "run_id": run_id,
                          "critic_findings": verdict,
                          "instructions": "Apply every finding. Keep the same deck and palette, fix all diagram and appeal issues, return the FULL corrected HTML only, complete through </html>.",
                          "previous_html": html_text}
        fixed, _u2 = writer.call_sail(DESIGN_SYSTEM, json.dumps(repair_payload, ensure_ascii=False),
                                      tier=tier, mode="design_critic_repair", run_id=run_id,
                                      timeout=420, temperature=0.4, max_tokens=max_tokens,
                                      reasoning_effort="none", model=model)
        fixed_html = strip_fences(fixed)
        if extract_slides(fixed_html) and "</html>" in fixed_html.lower():
            record["repaired"] = True
            try:
                open(os.path.join(ROOT, "runs", run_id, "design_precritic.html"), "w", encoding="utf-8").write(html_text)
            except Exception:
                pass
            return fixed_html, record
        record["repaired"] = False
        record["repair_rejected"] = "no slides or truncated"
        return html_text, record
    except Exception as e:
        record["error"] = str(e)[:200]
        return html_text, record


def load_palette(track, mood):
    """Resolve a named mood from tracks/<track>.palette.yaml into concrete colours.

    Returns {"tokens": {...}, "resolved": {canvas, ink, accent}, "mood": mood} or
    None when the mood is "auto" or unknown - the art director stays free then.
    """
    if not mood or mood == "auto":
        return None
    path = os.path.join(ROOT, "tracks", (track or "personal") + ".palette.yaml")
    if not os.path.isfile(path):
        return None
    tokens, moods = {}, {}
    section = key = None
    for raw in open(path, encoding="utf-8"):
        line = raw.rstrip("\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        k, _, v = line.strip().partition(":")
        v = v.strip().strip('"').strip("'")
        if indent == 0:
            section = k
            key = None
        elif indent == 2 and section == "tokens":
            tokens[k] = v
        elif indent == 2 and section == "moods":
            key = k
            moods[key] = {}
        elif indent >= 4 and section == "moods" and key:
            moods[key][k] = v
    chosen = moods.get(mood)
    if chosen is None:
        return None
    resolved = {}
    for role, ref in chosen.items():
        resolved[role] = tokens.get(ref, ref)
    return {"mood": mood, "resolved": resolved, "tokens": tokens}


def read_json(p, default=None):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return default


def write_json(p, d):
    import threading as _th
    os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
    tmp = "%s.tmp.%d.%d" % (p, os.getpid(), _th.get_ident())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
        f.flush(); os.fsync(f.fileno())
    os.replace(tmp, p)


def strip_fences(s):
    t = (s or "").strip()
    # pull HTML out of any ```html ... ``` block even if prose surrounds it
    m = re.search(r"```(?:html)?\s*\n(.*?)```", t, re.S | re.I)
    if m:
        t = m.group(1).strip()
    i = t.lower().find("<!doctype html")
    if i < 0:
        i = t.lower().find("<html")
    if i > 0:
        t = t[i:]
    j = t.lower().rfind("</html>")
    if j >= 0:
        t = t[:j + len("</html>")]
    return t.strip()


def extract_slides(html_text):
    """Extract root .slide div blocks by balanced <div> depth."""
    out = []
    pat = re.compile(r'<div\b[^>]*class=["\'][^"\']*\bslide\b[^"\']*["\'][^>]*>', re.I)
    tag_re = re.compile(r'<div\b[^>]*>|</div\s*>', re.I)
    pos = 0
    while True:
        m = pat.search(html_text, pos)
        if not m:
            break
        start = m.start()
        depth = 0
        end = None
        for tm in tag_re.finditer(html_text, start):
            if tm.group(0).lower().startswith("</div"):
                depth -= 1
            else:
                depth += 1
            if depth == 0:
                end = tm.end()
                break
        if end is None:
            break
        out.append(html_text[start:end])
        pos = end
    return out


def html_signature(run_id, brief, draft, ratio, note):
    payload = {"brief": brief, "draft": draft, "ratio": ratio, "note": note}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


def _facts_brief(facts):
    if not isinstance(facts, dict):
        return []
    out = []
    exa = facts.get("exa") or {}
    for bucket in ("news", "quotes", "keywords"):
        for it in (exa.get(bucket) or [])[:2]:
            if isinstance(it, dict) and it.get("url"):
                out.append({"title": (it.get("title") or "")[:100], "url": it.get("url"),
                            "date": it.get("date", ""), "snippet": (it.get("snippet") or "")[:160]})
    return out[:4]


def generate_design(run_id, ratio="1:1", note="", force=False, max_tokens=12000, tier=None, reasoning_effort=None):
    rdir = os.path.join(ROOT, "runs", run_id)
    wrap = read_json(os.path.join(rdir, "04_draft.json"))
    if not wrap:
        raise RuntimeError("04_draft.json missing")
    draft = wrap.get("draft", wrap)
    brief = read_json(os.path.join(rdir, "brief.json")) or {}
    facts = read_json(os.path.join(rdir, "02_facts.json"), {}) or {}
    W, H = RATIO_DIMS.get(ratio, (1080, 1080))
    img_inputs = []
    idir = os.path.join(rdir, "input")
    if os.path.isdir(idir):
        for fn in sorted(os.listdir(idir)):
            fp = os.path.join(idir, fn)
            if os.path.isfile(fp):
                img_inputs.append([fn, os.path.getmtime(fp)])
    sig_payload = {"brief": brief, "draft": draft, "ratio": ratio, "note": note, "images": img_inputs}
    sig = hashlib.sha256(json.dumps(sig_payload, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]
    meta_path = os.path.join(rdir, "design_meta.json")
    out_path = os.path.join(rdir, "design.html")
    if not force and os.path.isfile(out_path):
        meta = read_json(meta_path, {}) or {}
        if meta.get("signature") == sig and meta.get("ratio") == ratio:
            return {"ok": True, "skipped": True, "output": out_path, "meta": meta}
    track = brief.get("track") or draft.get("track") or "personal"
    fmt = brief.get("format") or draft.get("format") or "carousel"
    slide_count_setting = str(brief.get("slide_count") or "auto")
    mood = brief.get("color_mood") or "auto"
    visual = brief.get("visual") or draft.get("visual_mode") or "pure_html"
    imag_paths = []
    for rel in brief.get("images") or []:
        p = rel if os.path.isabs(rel) else os.path.join(ROOT, rel)
        if os.path.isfile(p):
            imag_paths.append(p)
    input_dir = os.path.join(rdir, "input")
    if os.path.isdir(input_dir):
        for fn in sorted(os.listdir(input_dir)):
            if fn.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                p = os.path.join(input_dir, fn)
                if p not in imag_paths:
                    imag_paths.append(p)
    tier = tier or brief.get("model_tier") or "asap"
    reasoning_effort = reasoning_effort or brief.get("reasoning_effort") or "low"
    # desired count: follow the brief/response, otherwise let the draft/story decide
    draft_slides = len(draft.get("slides") or []) if isinstance(draft.get("slides"), list) else 0
    draft_scenes = len(draft.get("scenes") or []) if isinstance(draft.get("scenes"), list) else 0
    if fmt in ("single_card", "single-card"):
        n = 1
    elif str(slide_count_setting).strip() in ("8+", "8"):
        n = 8 if str(slide_count_setting).strip() == "8" else "8+ (at least 8; story decides extra if needed)"
    elif str(slide_count_setting).isdigit():
        n = max(1, int(slide_count_setting))
    elif str(slide_count_setting) != "auto" and re.match(r"^\d+\s*[-–to]+\s*\d+$", str(slide_count_setting)):
        n = str(slide_count_setting)
    elif fmt in ("x_post", "x_thread"):
        if str(slide_count_setting).strip() == "auto":
            tweets = draft.get("tweets") if isinstance(draft.get("tweets"), list) else []
            n = len(tweets) or 1
        else:
            n = str(slide_count_setting).strip()
    elif fmt == "short_video":
        n = draft_scenes if draft_scenes else "auto (scenes decided by the draft/response)"
    elif draft_slides:
        n = draft_slides
    else:
        n = "auto (the story/draft decides; do not assume a fixed count)"
    html_budget_kb = 12
    try:
        n_budget = n if isinstance(n, int) else 0
        if not n_budget and isinstance(n, str):
            nums = re.findall(r"\d+", n)
            if nums: n_budget = int(max(int(x) for x in nums))
        if n_budget > 0:
            html_budget_kb = max(12, int(n_budget * 1.5) + 4)
            max_tokens = max(max_tokens, min(48000, 3000 + n_budget * 900))
    except Exception:
        pass
    tail = {
        "task": "bespoke_carousel_html",
        "run_id": run_id,
        "track": track,
        "format": fmt,
        "canvas": {"width": W, "height": H, "device_px": f"{W}x{H}", "safe_margin_px": 64, "export_scale": 2},
        "slide_count": n,
        "html_budget_kb": html_budget_kb,
        "color_mood": mood,
        "palette": load_palette(track, mood),
        "custom_style": brief.get("custom_style", ""),
        "visual_mode": visual,
        "idea": (brief.get("idea") or "")[:600],
        "draft": draft,
        "facts": _facts_brief(facts),
        "input_image_paths": imag_paths[:4],
        "stickman_available": os.path.isfile(os.path.join(ROOT, "assets", "personal", "stickman-ref.png")),
        "note": note[:600],
        "required_output": "Complete <!doctype html>... document with every slide as <div class=\"slide\" ...>...</div>; no markdown fences.",
    }
    # HTML wants room to finish: at 7000 tokens the asap model hit the cap twice and
    # returned zero slides (2026-12-21, 4m48s wasted). Default 12000, and a cheap
    # reasoning effort so thinking tokens do not eat the HTML budget.
    if reasoning_effort in (None, "", "low"):
        reasoning_effort = "none"
    content, usage = writer.call_sail(DESIGN_SYSTEM, json.dumps(tail, ensure_ascii=False), tier=tier,
                                      mode="design_html", run_id=run_id, timeout=420, temperature=0.7,
                                      max_tokens=max_tokens, reasoning_effort=reasoning_effort,
                                      model=brief.get("model") or None)
    try:
        open(os.path.join(rdir, "design_raw.txt"), "w", encoding="utf-8").write(content or "")
    except Exception:
        pass
    html_text = strip_fences(content)
    slides = extract_slides(html_text)
    truncated = "</html>" not in html_text.lower()
    if truncated and os.path.exists(os.path.join(rdir, "design_raw.txt")):
        try:
            open(os.path.join(rdir, "design_raw.txt"), "a", encoding="utf-8").write("\n<!-- TRUNCATED: no </html> in first response -->\n")
        except Exception:
            pass
    if not slides or truncated:
        # one repair request with concise reminder
        repair = json.dumps({"task": "repair_html", "problem": "HTML was truncated or missing .slide blocks. Return the FULL corrected HTML only, complete through </html>.", "previous": html_text[-4000:]}, ensure_ascii=False)
        content, usage2 = writer.call_sail(DESIGN_SYSTEM, repair, tier=tier, mode="design_html_repair",
                                          run_id=run_id, timeout=420, temperature=0.5, max_tokens=max_tokens,
                                          reasoning_effort="none", model=brief.get("model") or None)
        try:
            open(os.path.join(rdir, "design_raw.txt"), "w", encoding="utf-8").write(content or "")
        except Exception:
            pass
        html_text = strip_fences(content)
        slides = extract_slides(html_text)
    if not slides:
        raise RuntimeError("design HTML had no .slide blocks")
    context = {"ratio": ratio, "width": W, "height": H, "slide_count": len(slides),
               "draft_idea": (brief.get("idea") or "")[:400]}
    html_text, critic = critique_design(run_id, html_text, context, tier=tier,
                                        model=brief.get("model") or None, max_tokens=max_tokens)
    slides = extract_slides(html_text)
    if not slides:
        raise RuntimeError("design HTML had no .slide blocks after critic")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html_text)
    meta = {"run_id": run_id, "ratio": ratio, "w": W, "h": H, "signature": sig, "slide_count": len(slides),
            "track": track, "model": usage.get("model"), "tier": usage.get("tier"),
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "usage": usage, "slide_names": [re.search(r'data-name=["\']([^"\']*)', s).group(1) if re.search(r'data-name=["\']([^"\']*)', s) else f"slide-{i+1}" for i, s in enumerate(slides)], "critic": critic}
    write_json(meta_path, meta)
    return {"ok": True, "output": out_path, "meta": meta}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--ratio", default="1:1", choices=list(RATIO_DIMS.keys()))
    ap.add_argument("--note", default="")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--tier", default=None, choices=["asap", "balanced", "flex"])
    a = ap.parse_args()
    try:
        res = generate_design(a.run_id, a.ratio, a.note, a.force, tier=a.tier)
        print(json.dumps(res, ensure_ascii=False))
        return 0
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)[:400]}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
