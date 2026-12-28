#!/usr/bin/env python3
"""build_shorts_pack.py - build a Videen shorts-only pack from 04_draft.json.

Usage: build_shorts_pack.py --run-id ID [--synth-aai]
Writes runs/<id>/shorts/{videen_ops.json,tts_style.txt,tts_assemblyai.txt,image_prompts.txt}
Clean Videen-ready pack only. No FFmpeg slideshow preview.
Exit 0 ok/valid, 1 validation or build failure.
"""
import argparse, html, json, os, re, subprocess, sys
import design_html

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# ROOT is this repo. Before the 2026-12-28 split the file sat one level
# deeper, so two dirname()s landed on the repo; after the split they landed
# on /data/home and the cleanup looked in a tmp/ that is not this repo's.
WORK_TMP = os.path.join(ROOT, "tmp")
CHROME_PROFILE = os.path.join(WORK_TMP, "chrome-profile")
ALLOWED_OPS = {"patch_meta", "upsert_custom_fx", "add_track", "set_captions", "set_overlays"}
TRANSITIONS = {"cut", "fade", "flash", "slideLeft", "zoom", "wipeUp"}
FORBIDDEN_FX = re.compile(r"\b(window|document|localStorage|sessionStorage|indexedDB|fetch|XMLHttpRequest|WebSocket|EventSource|caches|BroadcastChannel|importScripts|navigator|eval|Function|self|globalThis|constructor|__proto__|prototype|postMessage|Worker|Blob|URL|location|parent|top|frames|opener|import)\b")


def read_json(p, default=None):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return default


def write_text(p, s):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)


def write_json(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)


def fx_code(track):
    # Theme comes from params (brief/draft), never a fixed amber/blue palette.
    return ("const hasHue=params.hue!==undefined&&params.hue!==null;"
            "const hue=hasHue?params.hue:0, sat=hasHue?55:0;"
            "const g=ctx.createRadialGradient(width*.5,height*.38,20,width*.5,height*.38,width*.72);"
            "const a=(.10+.06*Math.sin(t*2.2))*params.glow;g.addColorStop(0,`hsla(${hue},${sat}%,62%,${a})`);"
            "g.addColorStop(1,`hsla(${hue},${sat}%,62%,0)`);ctx.fillStyle=g;ctx.fillRect(0,0,width,height);"
            "for(let i=0;i<params.count;i++){const x=(rand()*width+Math.sin(t*1.7+i)*24+width)%width;"
            "const y=((rand()*height-t*params.speed*(.55+rand()*.6))%height+height)%height;"
            "const al=(.16+.26*rand())*(.72+.28*Math.sin(t*2+i));"
            "ctx.fillStyle=`hsla(${hue},${sat}%,66%,${al})`;ctx.beginPath();ctx.arc(x,y,1.2+rand()*2.6,0,6.283);ctx.fill();}")


def split_scenes(draft, brief):
    scenes = draft.get("scenes")
    out = []
    max_scene = None
    for src in (brief, draft):
        if isinstance(src, dict) and src.get("max_scene_sec") not in (None, ""):
            try: max_scene = max(1.0, float(src.get("max_scene_sec"))); break
            except Exception: pass
    if isinstance(scenes, list) and scenes:
        for i, s in enumerate(scenes, 1):
            if isinstance(s, dict):
                dv = s.get("duration_s")
                if dv in (None, ""): dv = s.get("duration")
                try: dur = float(dv) if dv not in (None, "") else None
                except Exception: dur = None
                out.append({"n": i, "visual": str(s.get("visual", "")),
                            "on_screen": str(s.get("on_screen", "")),
                            "duration": dur})
    if not out:
        script = str(draft.get("script", "")).strip()
        parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+|\n+", script) if p.strip()] or ["Short video"]
        for i, p in enumerate(parts, 1):
            words = p.split()
            est = len(words) / 2.6
            dur = max(0.8, min(max_scene, est)) if max_scene else max(0.8, est)
            out.append({"n": i, "visual": p[:120], "on_screen": " ".join(words[:5]), "duration": round(dur, 2)})
    # durations are dynamic: honor supplied timing, estimate only missing ones; cap only if explicitly requested
    for s in out:
        if s.get("duration") is None:
            words = len((s.get("on_screen") or s.get("visual") or "").split()) or 6
            est = words / 2.6
            s["duration"] = round(max(0.8, min(max_scene, est)) if max_scene else max(0.8, est), 2)
        dur = max(0.4, float(s["duration"]))
        if max_scene: dur = min(max_scene, dur)
        s["duration"] = round(dur, 2)
    return out


def _norm_hex(val, default):
    v = str(val or "").strip()
    if re.match(r"^#[0-9a-fA-F]{6}$", v): return v
    if re.match(r"^#[0-9a-fA-F]{3}$", v): return "#" + "".join(c * 2 for c in v[1:])
    return default


def _hue_from_hex(h):
    try:
        h = _norm_hex(h, "").lstrip("#")
        if len(h) != 6: return None
        r, g, b = [int(h[i:i+2], 16) / 255.0 for i in (0, 2, 4)]
        mx, mn = max(r, g, b), min(r, g, b)
        if mx == mn or (mx - mn) < 0.12: return None
        d = mx - mn
        if mx == r: hh = ((g - b) / d) % 6
        elif mx == g: hh = (b - r) / d + 2
        else: hh = (r - g) / d + 4
        return int(round(hh * 60)) % 360
    except Exception:
        return None


def _luminance(hex_colour):
    try:
        h = _norm_hex(hex_colour, "#0B0D12").lstrip("#")
        r, g, b = [int(h[i:i+2], 16) / 255.0 for i in (0, 2, 4)]
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    except Exception:
        return 0.1


def _rgba(hex_colour, alpha):
    h = _norm_hex(hex_colour, "#0B0D12").lstrip("#")
    return f"rgba({int(h[0:2],16)},{int(h[2:4],16)},{int(h[4:6],16)},{alpha})"


_COLOUR_ALIASES = {"background": "bg", "highlight": "accent", "text": "ink"}


def _canon_palette(src):
    pal = {}
    for k in ("palette", "theme", "colors"):
        if isinstance(src.get(k), dict):
            for kk, vv in src[k].items():
                pal[_COLOUR_ALIASES.get(kk, kk)] = vv
    return pal


def _canon_direct(src):
    out = {}
    for src_key in ("bg", "background", "accent", "accent_solid", "ink", "text", "highlight", "accent_hue"):
        if src.get(src_key) not in (None, ""):
            out[_COLOUR_ALIASES.get(src_key, src_key)] = src[src_key]
    return out


def _theme(brief, draft, track):
    """Resolve theme from the response/draft/brief; neutral defaults only if nothing supplied."""
    theme = {}
    if isinstance(draft, dict):
        theme.update(_canon_palette(draft))
        theme.update(_canon_direct(draft))
    if isinstance(brief, dict):
        bpal = _canon_palette(brief)
        bdirect = _canon_direct(brief)
        if bpal:
            # a brief palette replaces the generated draft palette as one unit
            theme = dict(bpal)
        theme.update(bpal)
        theme.update(bdirect)
        # direct overrides invalidate stale dependent keys from the draft
        if "accent" in bdirect or "accent_solid" in bdirect:
            if "accent_solid" not in bpal and "accent_solid" not in bdirect:
                theme.pop("accent_solid", None)
        if "accent" in bdirect or "accent_solid" in bdirect or "accent_hue" in bdirect:
            if "accent_hue" not in bpal and "accent_hue" not in bdirect:
                theme.pop("accent_hue", None)
        if "bg" in bdirect or "bg" in bpal:
            if "ink" not in bpal and "ink" not in bdirect:
                theme.pop("ink", None)
    bg = _norm_hex(theme.get("bg") or theme.get("background"), "#0B0D12")
    accent = _norm_hex(theme.get("accent") or theme.get("highlight"), "#D9DDE3")
    accent_solid = _norm_hex(theme.get("accent_solid") or accent, accent)
    contrast_ink = "#111111" if _luminance(bg) > 0.6 else "#FFFFFF"
    ink = _norm_hex(theme.get("ink") or theme.get("text"), contrast_ink)
    hue = theme.get("accent_hue")
    if hue not in (None, ""):
        try: hue = int(float(hue)) % 360
        except Exception: hue = None
    else:
        hue = _hue_from_hex(accent_solid)
    return bg, accent, accent_solid, hue, ink


def make_ops(track, brief, draft, scenes):
    brief = brief if isinstance(brief, dict) else {}
    draft = draft if isinstance(draft, dict) else {}
    bg, accent, accent_solid, hue, ink = _theme(brief, draft, track)
    fx_id = "sceneAtmosphere"
    try: pcount = max(1, min(200, int(brief.get("particle_count") or draft.get("particle_count") or 28)))
    except Exception: pcount = 28
    fx_params = {"glow": 0.5, "count": pcount, "speed": 70}
    if hue is not None: fx_params["hue"] = hue
    ratio = brief.get("ratio") or draft.get("ratio") or "9:16"
    if ratio not in design_html.RATIO_DIMS:
        ratio = "9:16"
    try: fps = int(brief.get("fps") or draft.get("fps") or 30)
    except Exception: fps = 30
    if fps not in (24, 30): fps = 24 if fps < 27 else 30
    res = brief.get("res") or draft.get("res") or "1080p"
    if res not in ("720p", "1080p"): res = "1080p"
    ops = [{"op": "patch_meta", "patch": {"title": (draft.get("hook") or draft.get("format") or "Short")[:80],
                                          "ratio": ratio, "fps": fps, "res": res, "bg": bg, "fill": True}},
           {"op": "upsert_custom_fx", "id": fx_id, "def": {"params": fx_params, "code": fx_code(track)}}]
    if "transitions" in brief: trans_seq = brief.get("transitions")
    elif "transitions" in draft: trans_seq = draft.get("transitions")
    else: trans_seq = ["slideLeft", "zoom", "wipeUp", "flash", "fade", "cut"]
    if isinstance(trans_seq, str):
        trans_seq = [t for t in re.split(r"[,\s]+", trans_seq.strip()) if t]
    if not isinstance(trans_seq, (list, tuple)):
        trans_seq = ["cut"]
    trans_seq = [str(t) for t in trans_seq if isinstance(t, str) and t in TRANSITIONS] or ["cut"]
    if "anims" in brief: anim_seq = brief.get("anims")
    elif "anims" in draft: anim_seq = draft.get("anims")
    else: anim_seq = [
        {"from": {"scale": 0.94, "x": -34, "y": 14, "rot": -1.5, "opacity": 0.72}, "to": {"scale": 1.08, "x": 10, "y": -8, "rot": 0.4, "opacity": 1}},
        {"from": {"scale": 1.06, "x": 28, "y": -12, "rot": 1.2, "opacity": 0.8}, "to": {"scale": 1.14, "x": -8, "y": 6, "rot": -0.3, "opacity": 1}},
        {"from": {"scale": 0.9, "x": 0, "y": 36, "rot": 0, "opacity": 0.65}, "to": {"scale": 1.1, "x": 0, "y": -10, "rot": 0.2, "opacity": 1}},
    ]
    if not isinstance(anim_seq, (list, tuple)) or not anim_seq:
        anim_seq = [{"from": {"scale": 0.94, "x": -34, "y": 14, "rot": -1.5, "opacity": 0.72}, "to": {"scale": 1.08, "x": 10, "y": -8, "rot": 0.4, "opacity": 1}}]
    anim_seq = [a for a in anim_seq if isinstance(a, dict) and isinstance(a.get("from"), dict) and isinstance(a.get("to"), dict)] or [{"from": {"scale": 0.94, "x": -34, "y": 14, "rot": -1.5, "opacity": 0.72}, "to": {"scale": 1.08, "x": 10, "y": -8, "rot": 0.4, "opacity": 1}}]
    t = 0.0
    for i, s in enumerate(scenes, 1):
        anim = anim_seq[(i - 1) % len(anim_seq)]
        tr = {"id": f"scene_{i:02d}", "type": "card", "label": f"scene_{i:02d} (placeholder asset)", "duration": s["duration"],
              "fit": "cover", "look": "none", "brightness": 0, "contrast": 0,
              "anim": {"ease": "expoOut", "from": anim["from"], "to": anim["to"]},
              "transition": {"type": trans_seq[(i - 1) % len(trans_seq)], "sec": 0.28},
              "fx": [{"id": fx_id, "params": fx_params}],
              "card": {"headline": "", "subtext": "", "badge": "", "bg1": bg, "bg2": bg, "accent": accent_solid,
                       "textColor": ink, "layout": "visual"}}
        ops.append({"op": "add_track", "index": i - 1, "track": tr})
        t += s["duration"]
    # captions from script split into short lines
    script = str(draft.get("script", "")).strip() or str(draft.get("hook", "")).strip() or "Short video"
    words = script.split()
    try: chunk_n = max(1, int(brief.get("caption_words") or draft.get("caption_words") or 4))
    except Exception: chunk_n = 4
    max_words_opt = brief.get("max_words_per_caption") or draft.get("max_words_per_caption")
    if max_words_opt:
        try: chunk_n = min(chunk_n, max(1, int(max_words_opt)))
        except Exception: pass
    chunks = [" ".join(words[i:i + chunk_n]) for i in range(0, len(words), chunk_n)] or ["Short video"]
    rate = max(1.8, min(3.2, len(words) / max(total_dur(scenes), 1)))
    cap_items, cur = [], 0.0
    cap_total = total_dur(scenes)
    for i, ch in enumerate(chunks, 1):
        if cur >= cap_total - 0.05:
            break
        dur = len(ch.split()) / rate
        try:
            mn = brief.get("caption_min_sec", draft.get("caption_min_sec"))
            mx = brief.get("caption_max_sec", draft.get("caption_max_sec"))
            if mn is not None: dur = max(dur, float(mn))
            if mx is not None: dur = min(dur, float(mx))
        except Exception:
            pass
        dur = max(0.05, min(dur, max(0.05, cap_total - cur)))
        cap_items.append({"id": f"c{i}", "text": ch, "start": round(cur, 2), "end": round(cur + dur, 2)})
        cur += dur
    cap_font = brief.get("caption_font") or draft.get("caption_font") or "sans-serif"
    try: cap_size = int(brief.get("caption_size") or draft.get("caption_size") or 40)
    except Exception: cap_size = 40
    cap_style = {"preset": "classic", "font": cap_font, "size": cap_size, "y": 0.78,
                 "color": ink, "highlight": accent, "bg": _rgba(bg, 0.72), "anim": "pop"}
    for src in (draft, brief):
        cs = src.get("caption_style") if isinstance(src, dict) else None
        if isinstance(cs, dict): cap_style.update(cs)
    try: cap_style["y"] = max(0.5, min(0.92, float(cap_style.get("y", 0.78))))
    except Exception: cap_style["y"] = 0.78
    ops.append({"op": "set_captions", "style": cap_style, "items": cap_items})
    # Overlays are opt-in from the response/draft only; default is captions only.
    if "overlays" in brief: overlay_items = brief.get("overlays")
    elif "overlays" in draft: overlay_items = draft.get("overlays")
    else: overlay_items = []
    if not isinstance(overlay_items, list): overlay_items = []
    ops.append({"op": "set_overlays", "items": overlay_items})
    return {"summary": f"Shorts-only {ratio} pack for {track}; scene_01..scene_{len(scenes):02d} ids are placeholder assets for Videen import.", "ops": ops}


def total_dur(scenes):
    return sum(float(s.get("duration", 3)) for s in scenes)


def validate_ops(pack):
    errs = []
    ops = pack.get("ops")
    if not isinstance(ops, list) or not ops:
        return ["missing ops list"]
    for op in ops:
        if op.get("op") not in ALLOWED_OPS:
            errs.append("disallowed op " + str(op.get("op")))
        if op.get("op") == "patch_meta":
            p = op.get("patch", {})
            if p.get("ratio") not in design_html.RATIO_DIMS or p.get("fps") not in (24, 30) or p.get("res") not in ("720p", "1080p") or p.get("fill") is not True:
                errs.append("patch_meta bounds mismatch")
            if not re.match(r"^#[0-9a-fA-F]{6}$", str(p.get("bg", ""))):
                errs.append("patch_meta bg invalid")
        if op.get("op") == "upsert_custom_fx":
            code = (op.get("def") or {}).get("code", "")
            if FORBIDDEN_FX.search(code):
                errs.append("custom fx forbidden token")
            if len(code) > 20000:
                errs.append("custom fx too long")
        if op.get("op") == "add_track":
            tr = op.get("track", {})
            if not isinstance(tr, dict):
                errs.append("track must be an object"); continue
            anim = tr.get("anim", {})
            if not isinstance(anim, dict):
                errs.append(f"{tr.get('id')} anim must be an object"); anim = {}
            for side in ("from", "to"):
                pose = anim.get(side, {})
                if not isinstance(pose, dict):
                    errs.append(f"{tr.get('id')} {side} must be an object"); continue
                if set(pose.keys()) != {"scale", "x", "y", "rot", "opacity"}:
                    errs.append(f"{tr.get('id')} {side} keys mismatch")
                try:
                    sc, px, py = float(pose.get("scale", 0)), float(pose.get("x", 0)), float(pose.get("y", 0))
                    rr, opv = float(pose.get("rot", 0)), float(pose.get("opacity", 0))
                except (TypeError, ValueError):
                    errs.append(f"{tr.get('id')} {side} pose values must be numbers"); continue
                if not (0.5 <= sc <= 2.2):
                    errs.append(f"{tr.get('id')} {side} scale out of bounds")
                if not (-240 <= px <= 240 and -240 <= py <= 240):
                    errs.append(f"{tr.get('id')} {side} x/y out of bounds")
                if not (-35 <= rr <= 35):
                    errs.append(f"{tr.get('id')} {side} rot out of bounds")
                if not (0 <= opv <= 1):
                    errs.append(f"{tr.get('id')} {side} opacity out of bounds")
            tr_cfg = tr.get("transition") or {}
            if not isinstance(tr_cfg, dict) or tr_cfg.get("type") not in TRANSITIONS:
                errs.append(f"{tr.get('id')} transition invalid")
        if op.get("op") == "set_captions":
            try:
                cy = float((op.get("style") or {}).get("y", 0.78))
                if not (0.5 <= cy <= 0.92):
                    errs.append("captions y out of safe range")
            except (TypeError, ValueError):
                errs.append("captions y must be a number")
        if op.get("op") == "set_overlays":
            # clearance must follow the actual caption y in this payload (default 0.78)
            cap_ys = []
            for oo in ops:
                if isinstance(oo, dict) and oo.get("op") == "set_captions":
                    try: cap_ys.append(float((oo.get("style") or {}).get("y", 0.78)))
                    except (TypeError, ValueError): cap_ys.append(0.78)
            cap_y = cap_ys[-1] if cap_ys else 0.78
            for it in op.get("items", []) or []:
                if not isinstance(it, dict):
                    errs.append("overlay item must be an object"); continue
                try: oy = float(it.get("y", 0))
                except (TypeError, ValueError):
                    errs.append("overlay y must be a number"); continue
                if not (0.0 <= oy <= 1.0):
                    errs.append("overlay y out of frame bounds")
                if abs(oy - cap_y) < 0.14:
                    errs.append("overlay enters caption clearance")
    return errs


def clean_aai_text(s):
    s = re.sub(r"<[^>]+>", "", s or "")
    s = re.sub(r"\[[^\]]+\]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def count_tags(s):
    return len(re.findall(r"<[^>]+>", s or ""))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--synth-aai", action="store_true")
    ap.add_argument("--ratio", default="", choices=[""] + list(design_html.RATIO_DIMS.keys()))
    a = ap.parse_args()
    rid = a.run_id
    rdir = os.path.join(ROOT, "runs", rid)
    wrap = read_json(os.path.join(rdir, "04_draft.json"))
    if not wrap:
        print(json.dumps({"ok": False, "error": "04_draft.json missing"})); return 1
    draft = wrap.get("draft", wrap)
    brief = read_json(os.path.join(rdir, "brief.json")) or read_json(os.path.join(ROOT, "state", "brief.json"), {}) or {}
    brief = dict(brief) if isinstance(brief, dict) else {}
    if a.ratio:
        brief["ratio"] = a.ratio
    if brief.get("ratio") not in design_html.RATIO_DIMS:
        # normalize once so pack, image prompts and result agree with make_ops
        brief["ratio"] = a.ratio if a.ratio in design_html.RATIO_DIMS else (draft.get("ratio") if draft.get("ratio") in design_html.RATIO_DIMS else "9:16")
    track = brief.get("track") or draft.get("track") or "personal"
    scenes = split_scenes(draft, brief)
    pack = make_ops(track, brief, draft, scenes)
    errs = validate_ops(pack)
    if errs:
        print(json.dumps({"ok": False, "validation_errors": errs})); return 1
    outdir = os.path.join(rdir, "shorts")
    os.makedirs(outdir, exist_ok=True)
    write_json(os.path.join(outdir, "videen_ops.json"), pack)
    # TTS files
    tg = draft.get("tts_style") or draft.get("tts_assemblyai") or {}
    style = str(tg.get("style") or "Warm, grounded, steady pace.")
    text = str(tg.get("text") or draft.get("script") or "")
    if count_tags(text) > 6:
        # keep at most 6 tags, stripping extras
        seen = [0]
        def cap(m):
            seen[0] += 1
            return m.group(0) if seen[0] <= 6 else ""
        text = re.sub(r"<[^>]+>", cap, text)
    write_text(os.path.join(outdir, "tts_style.txt"), f"Style: {style}\nText: {text.strip()}\n")
    aai = (draft.get("tts_assemblyai") or {}).get("text") or clean_aai_text(text)
    aai_clean = clean_aai_text(aai)
    write_text(os.path.join(outdir, "tts_assemblyai.txt"), aai_clean + "\n")
    # image prompts only if ai art / stickman active
    visual = str(brief.get("visual") or draft.get("visual_mode") or "").lower()
    img_path = os.path.join(outdir, "image_prompts.txt")
    lines = ["# Videen MCP hook placeholder: once Videen MCP is wired, generated scene images attach here as scene_01..scene_N."]
    if visual in ("ai_art_prompt", "stickman", "stickman_ref"):
        for s in scenes:
            desc = s.get("visual") or s.get("on_screen") or "symbolic scene"
            ratio_txt = brief.get("ratio") or draft.get("ratio") or "9:16"
            top_band = brief.get("top_safe_band") or draft.get("top_safe_band") or "0.08-0.18"
            cap_y = 0.78
            for src in (brief, draft):
                if not isinstance(src, dict): continue
                cs = src.get("caption_style")
                if isinstance(cs, dict) and cs.get("y") is not None:
                    try: cap_y = float(cs.get("y")); break
                    except Exception: pass
                if src.get("caption_y") is not None:
                    try: cap_y = float(src.get("caption_y")); break
                    except Exception: pass
            cap_y = max(0.5, min(0.92, cap_y))
            bot_band = brief.get("bottom_safe_band") or draft.get("bottom_safe_band") or f"{max(0.5, cap_y-0.12):.2f}-{min(1.0, cap_y+0.12):.2f}"
            lines.append(f"Scene {s['n']:02d} ({ratio_txt}, text-free, no captions): {desc}. Reserve calm empty bands at y {top_band} top and y {bot_band} bottom for overlays/captions; keep subject in middle; soft light matching the brief's style, cohesive palette.")
    else:
        lines.append("# AI art / stickman mode not active; enable one of those visual modes for scene prompts.")
    write_text(img_path, "\n".join(lines) + "\n")
    result = {"ok": True, "run_id": rid, "track": track, "ratio": brief.get("ratio") or draft.get("ratio") or "9:16", "output": outdir,
              "files": sorted(os.listdir(outdir)), "scenes": len(scenes), "validation": "passed"}
    print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
