#!/usr/bin/env python3
"""build_shorts_pack.py - build a Videen shorts-only pack from 04_draft.json.

Usage: build_shorts_pack.py --run-id ID [--synth-aai]
Writes runs/<id>/shorts/{videen_ops.json,tts_gemini.txt,tts_assemblyai.txt,image_prompts.txt}
Clean Videen-ready pack only. No FFmpeg slideshow preview.
Exit 0 ok/valid, 1 validation or build failure.
"""
import argparse, html, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORK_TMP = os.path.join(os.path.dirname(os.path.dirname(HERE)), "tmp")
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
    return ("const hue=params.hue===undefined?210:params.hue;"
            "const g=ctx.createRadialGradient(width*.5,height*.38,20,width*.5,height*.38,width*.72);"
            "const a=(.10+.06*Math.sin(t*2.2))*params.glow;g.addColorStop(0,`hsla(${hue},55%,62%,${a})`);"
            "g.addColorStop(1,`hsla(${hue},55%,62%,0)`);ctx.fillStyle=g;ctx.fillRect(0,0,width,height);"
            "for(let i=0;i<params.count;i++){const x=(rand()*width+Math.sin(t*1.7+i)*24+width)%width;"
            "const y=((rand()*height-t*params.speed*(.55+rand()*.6))%height+height)%height;"
            "const al=(.16+.26*rand())*(.72+.28*Math.sin(t*2+i));"
            "ctx.fillStyle=`hsla(${hue},55%,66%,${al})`;ctx.beginPath();ctx.arc(x,y,1.2+rand()*2.6,0,6.283);ctx.fill();}")


def split_scenes(draft, brief):
    scenes = draft.get("scenes")
    out = []
    if isinstance(scenes, list) and scenes:
        for i, s in enumerate(scenes, 1):
            if isinstance(s, dict):
                dv = s.get("duration_s", s.get("duration"))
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
            dur = max(0.8, len(words) / 2.6)
            out.append({"n": i, "visual": "", "on_screen": "", "duration": round(dur, 2)})
    # durations are dynamic: honor supplied timing, estimate only missing ones; no hard scene cap
    for s in out:
        if s.get("duration") is None:
            words = len((s.get("on_screen") or s.get("visual") or "").split()) or 6
            s["duration"] = round(max(0.8, min(20.0, words / 2.6)), 2)
        s["duration"] = round(max(0.4, float(s["duration"])), 2)
    return out


def _theme(brief, draft, track):
    """Resolve theme from the response/draft/brief; neutral defaults only if nothing supplied."""
    theme = {}
    for source in (draft, brief):
        for key in ("palette", "theme", "colors"):
            if isinstance(source.get(key), dict):
                theme.update(source[key])
        for key in ("bg", "background", "accent", "accent_solid", "ink", "highlight", "accent_hue"):
            if source.get(key) not in (None, ""):
                theme[key] = source[key]
    bg = theme.get("bg") or theme.get("background") or "#0B0D12"
    accent = theme.get("accent") or theme.get("highlight") or "#D9DDE3"
    accent_solid = theme.get("accent_solid") or accent
    hue = theme.get("accent_hue", 210)
    try: hue = int(float(hue))
    except Exception: hue = 210
    return bg, accent, accent_solid, hue


def make_ops(track, brief, draft, scenes):
    bg, accent, accent_solid, hue = _theme(brief, draft, track)
    fx_id = "sceneAtmosphere"
    fx_params = {"glow": 0.5, "count": int(brief.get("particle_count", draft.get("particle_count", 28)) or 28), "speed": 70, "hue": hue}
    ratio = brief.get("ratio") or draft.get("ratio") or "9:16"
    fps = int(brief.get("fps") or draft.get("fps") or 30)
    res = brief.get("res") or draft.get("res") or "1080p"
    ops = [{"op": "patch_meta", "patch": {"title": (draft.get("hook") or draft.get("format") or "Short")[:80],
                                          "ratio": ratio, "fps": fps, "res": res, "bg": bg, "fill": True}},
           {"op": "upsert_custom_fx", "id": fx_id, "def": {"params": fx_params, "code": fx_code(track)}}]
    trans_seq = brief.get("transitions") or draft.get("transitions") or ["slideLeft", "zoom", "wipeUp", "flash", "fade", "cut"]
    anim_seq = draft.get("anims") or brief.get("anims") or [
        {"from": {"scale": 0.94, "x": -34, "y": 14, "rot": -1.5, "opacity": 0.72}, "to": {"scale": 1.08, "x": 10, "y": -8, "rot": 0.4, "opacity": 1}},
        {"from": {"scale": 1.06, "x": 28, "y": -12, "rot": 1.2, "opacity": 0.8}, "to": {"scale": 1.14, "x": -8, "y": 6, "rot": -0.3, "opacity": 1}},
        {"from": {"scale": 0.9, "x": 0, "y": 36, "rot": 0, "opacity": 0.65}, "to": {"scale": 1.1, "x": 0, "y": -10, "rot": 0.2, "opacity": 1}},
    ]
    t = 0.0
    for i, s in enumerate(scenes, 1):
        anim = anim_seq[(i - 1) % len(anim_seq)]
        tr = {"id": f"scene_{i:02d}", "type": "card", "label": f"scene_{i:02d} (placeholder asset)", "duration": s["duration"],
              "fit": "cover", "look": "none", "brightness": 0, "contrast": 0,
              "anim": {"ease": "expoOut", "from": anim["from"], "to": anim["to"]},
              "transition": {"type": trans_seq[(i - 1) % len(trans_seq)], "sec": 0.28},
              "fx": [{"id": fx_id, "params": fx_params}],
              "card": {"headline": "", "subtext": "", "badge": "", "bg1": bg, "bg2": bg, "accent": accent_solid,
                       "textColor": "#FFFFFF", "layout": "visual"}}
        ops.append({"op": "add_track", "index": i - 1, "track": tr})
        t += s["duration"]
    # captions from script split into short lines
    script = str(draft.get("script", "")).strip() or str(draft.get("hook", "")).strip() or "Short video"
    words = script.split()
    chunk_n = max(1, int(brief.get("caption_words", draft.get("caption_words", 4)) or 4))
    chunks = [" ".join(words[i:i + chunk_n]) for i in range(0, len(words), chunk_n)] or ["Short video"]
    rate = max(1.8, min(3.2, len(words) / max(total_dur(scenes), 1)))
    cap_items, cur = [], 0.0
    for i, ch in enumerate(chunks, 1):
        dur = max(0.7, min(2.6, len(ch.split()) / rate))
        if cur >= total_dur(scenes) - 0.2:
            break
        dur = min(dur, max(0.5, total_dur(scenes) - cur))
        cap_items.append({"id": f"c{i}", "text": ch, "start": round(cur, 2), "end": round(cur + dur, 2)})
        cur += dur
    ops.append({"op": "set_captions", "style": {"preset": "classic", "font": "DM Sans", "size": 40, "y": 0.78,
                                                 "color": "#FFFFFF", "highlight": accent, "bg": "rgba(11,16,32,0.72)", "anim": "pop"},
                "items": cap_items})
    # Overlays are opt-in from the response/draft only; default is captions only.
    overlay_items = brief.get("overlays") or draft.get("overlays") or []
    ops.append({"op": "set_overlays", "items": overlay_items})
    return {"summary": f"Shorts-only 9:16 pack for {track}; scene_01..scene_{len(scenes):02d} ids are placeholder assets for Videen import.", "ops": ops}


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
            if p.get("ratio") not in ("9:16", "4:5", "3:4", "1:1", "16:9", "5:4") or p.get("fps") not in (24, 30) or p.get("res") not in ("720p", "1080p") or p.get("fill") is not True:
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
            anim = tr.get("anim", {})
            for side in ("from", "to"):
                pose = anim.get(side, {})
                if set(pose.keys()) != {"scale", "x", "y", "rot", "opacity"}:
                    errs.append(f"{tr.get('id')} {side} keys mismatch")
                if not (0.5 <= pose.get("scale", 0) <= 2.2):
                    errs.append(f"{tr.get('id')} {side} scale out of bounds")
                if not (-240 <= pose.get("x", 0) <= 240 and -240 <= pose.get("y", 0) <= 240):
                    errs.append(f"{tr.get('id')} {side} x/y out of bounds")
                if not (-35 <= pose.get("rot", 0) <= 35):
                    errs.append(f"{tr.get('id')} {side} rot out of bounds")
                if not (0 <= pose.get("opacity", 0) <= 1):
                    errs.append(f"{tr.get('id')} {side} opacity out of bounds")
            if (tr.get("transition") or {}).get("type") not in TRANSITIONS:
                errs.append(f"{tr.get('id')} transition invalid")
        if op.get("op") == "set_captions":
            if (op.get("style") or {}).get("y") != 0.78:
                errs.append("captions y must be 0.78")
        if op.get("op") == "set_overlays":
            for it in op.get("items", []):
                if it.get("kind") == "pill" and not (0.02 <= float(it.get("y", 0)) <= 0.25):
                    errs.append("pill overlay y out of top safe zone")
                if abs(float(it.get("y", 0)) - 0.78) < 0.14:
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
    a = ap.parse_args()
    rid = a.run_id
    rdir = os.path.join(ROOT, "runs", rid)
    wrap = read_json(os.path.join(rdir, "04_draft.json"))
    if not wrap:
        print(json.dumps({"ok": False, "error": "04_draft.json missing"})); return 1
    draft = wrap.get("draft", wrap)
    brief = read_json(os.path.join(rdir, "brief.json")) or read_json(os.path.join(ROOT, "state", "brief.json"), {}) or {}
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
    tg = draft.get("tts_gemini") or {}
    style = str(tg.get("style") or "Warm, grounded, steady pace.")
    text = str(tg.get("text") or draft.get("script") or "")
    if count_tags(text) > 6:
        # keep at most 6 tags, stripping extras
        seen = [0]
        def cap(m):
            seen[0] += 1
            return m.group(0) if seen[0] <= 6 else ""
        text = re.sub(r"<[^>]+>", cap, text)
    write_text(os.path.join(outdir, "tts_gemini.txt"), f"Style: {style}\nText: {text.strip()}\n")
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
            lines.append(f"Scene {s['n']:02d} (9:16, text-free, no captions): {desc}. Reserve calm empty bands at y 0.08-0.18 top and y 0.74-0.92 bottom for overlays/captions; keep subject in middle; cinematic soft light, cohesive palette.")
    else:
        lines.append("# AI art / stickman mode not active; enable one of those visual modes for scene prompts.")
    write_text(img_path, "\n".join(lines) + "\n")
    result = {"ok": True, "run_id": rid, "track": track, "output": outdir,
              "files": sorted(os.listdir(outdir)), "scenes": len(scenes), "validation": "passed"}
    print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
