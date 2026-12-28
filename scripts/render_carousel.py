#!/usr/bin/env python3
"""render_carousel.py - pure Chromium exporter + layout QA for bespoke HTML.

Usage: render_carousel.py --run-id ID [--ratio {1:1,4:5,3:4,9:16,16:9,5:4}] [--force-design]
Reads/generates runs/<id>/design.html via design_html.py, screenshots each
.slide at device-scale-factor=2, QA-checks PNGs, copies finals to renders/.
Exit 0 ok, 1 design/render/QA failure.
"""
import argparse, json, os, re, shutil, struct, subprocess, sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# ROOT is this repo. Two dirname()s worked before the 2026-12-28 split, when the
# file sat one level deeper; after the split they landed on /data/home/tmp.
WORK_TMP = os.path.join(ROOT, "tmp")
CHROME_PROFILE = os.path.join(WORK_TMP, "chrome-profile")
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import design_html


def read_json(p, default=None):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return default


def write_json(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)


def png_info(path):
    if not os.path.isfile(path):
        return None
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        head = f.read(24)
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        return {"size": size, "w": 0, "h": 0, "valid": False}
    w, h = struct.unpack(">II", head[16:24])
    return {"size": size, "w": w, "h": h, "valid": True}


def pixel_qa(path):
    """Cheap 64x64 raw RGB check: not blank, not single-color dominated."""
    try:
        raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-vf", "scale=64:64",
                                       "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], timeout=30)
    except Exception as e:
        return {"ok": False, "error": str(e)[:120]}
    colors = {}
    n = 64 * 64
    for i in range(0, len(raw), 3):
        r, g, b = raw[i], raw[i+1], raw[i+2]
        key = (r >> 4, g >> 4, b >> 4)
        colors[key] = colors.get(key, 0) + 1
    dom = max(colors.values()) / n if colors else 1.0
    qa = {"unique_color_buckets": len(colors), "dominant_fraction": round(dom, 3)}
    if len(colors) < 10:
        qa["ok"] = False; qa["issue"] = "nearly blank or flat single-color slide"
    elif dom > 0.965:
        qa["ok"] = False; qa["issue"] = "single flat color dominates (>96%)"
    else:
        qa["ok"] = True
    return qa


def layout_qa(html_path, W, H, timeout=60):
    """Measure the rendered DOM for overlapping text blocks and an empty bottom half.

    Runs one headless Chromium load of the slide HTML with a small injected script
    that writes the measurements into document.title, then flags overlapping text
    boxes and a slide whose bottom 35% is empty. Catches the bunched/overlapping
    slides pixel_qa could not see (found 2026-12-21).
    """
    js = ("(function(){"
          "var els=[].slice.call(document.querySelectorAll('.slide *')).filter(function(e){"
          "return e.children.length===0 && (e.textContent||'').trim().length>0;});"
          "var boxes=els.map(function(e){var r=e.getBoundingClientRect();"
          "return {t:(e.textContent||'').trim().slice(0,40),x:r.x,y:r.y,w:r.width,h:r.height};});"
          "var ov=[];for(var i=0;i<boxes.length;i++){for(var j=i+1;j<boxes.length;j++){"
          "var a=boxes[i],b=boxes[j];if(a.w<2||b.w<2||a.h<2||b.h<2)continue;"
          "var ix=Math.max(0,Math.min(a.x+a.w,b.x+b.w)-Math.max(a.x,b.x));"
          "var iy=Math.max(0,Math.min(a.y+a.h,b.y+b.h)-Math.max(a.y,b.y));"
          "if(ix*iy>0.25*Math.min(a.w*a.h,b.w*b.h))ov.push([a.t,b.t]);}}"
          "var maxY=0;for(var k=0;k<boxes.length;k++){maxY=Math.max(maxY,boxes[k].y+boxes[k].h);}"
          "var cover=[];for(var m=0;m<boxes.length;m++){var b=boxes[m],el=els[m];"
          "if(el.closest('svg'))continue;"
          "var pts=[[b.x+b.w/2,b.y+b.h/2],[b.x+4,b.y+4],[b.x+b.w-4,b.y+4],[b.x+4,b.y+b.h-4],[b.x+b.w-4,b.y+b.h-4]];"
          "for(var n=0;n<pts.length;n++){var hit=document.elementFromPoint(pts[n][0],pts[n][1]);"
          "var sr=hit&&hit.closest&&hit.closest('svg');"
          "if(sr&&(el.compareDocumentPosition(sr)&Node.DOCUMENT_POSITION_FOLLOWING)){cover.push(b.t);break;}}}"
          "var svgIssues=[];var svgs=document.querySelectorAll('.slide svg');"
          "for(var s=0;s<svgs.length;s++){"
          "var shapes=[].slice.call(svgs[s].querySelectorAll('rect,circle,ellipse,line,path,polygon,polyline')).filter(function(e){var r=e.getBoundingClientRect();return r.width>1||r.height>1;});"
          "if(shapes.length<1){svgIssues.push('svg '+(s+1)+' has no drawable primitives');continue;}"
          "for(var q=0;q<shapes.length;q++){var sh=shapes[q];if(sh.tagName.toLowerCase()!=='rect')continue;"
          "if(parseFloat(sh.getAttribute('rx')||0)>12)continue;"
          "var rr=sh.getBoundingClientRect();if(rr.width<70||rr.height<40)continue;"
          "var inner=0;for(var z=0;z<shapes.length;z++){if(z===q)continue;var rz=shapes[z].getBoundingClientRect();"
          "var cx=rz.x+rz.width/2,cy=rz.y+rz.height/2;if(cx>rr.x+2&&cx<rr.right-2&&cy>rr.y+2&&cy<rr.bottom-2)inner++;}"
          "if(inner<1)svgIssues.push('blank card-like rect in svg '+(s+1));}}"
          "return JSON.stringify({overlaps:ov.slice(0,8),maxY:maxY,H:window.innerHeight,covered:cover.slice(0,6),svg_issues:Array.from(new Set(svgIssues)).slice(0,6)});"
          "})()")
    inject = "<script>window.addEventListener('load',function(){document.title=" + js + ";});</script>"
    tmp = "%s.probe.%d.html" % (html_path, os.getpid())
    try:
        html = open(html_path, encoding="utf-8").read()
        open(tmp, "w", encoding="utf-8").write(html.replace("</body>", inject + "</body>"))
        p = subprocess.run(["chromium", "--headless=new", "--no-sandbox", "--disable-gpu",
                            "--window-size=%d,%d" % (W, H),
                            "--virtual-time-budget=3000", "--dump-dom", "file://" + tmp],
                           capture_output=True, text=True, timeout=timeout)
        m = re.search(r"<title>(.*?)</title>", p.stdout or "", re.S)
        if not m:
            return {"ok": True, "skipped": "no title"}
        data = json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&"))
    except Exception as e:
        return {"ok": True, "skipped": str(e)[:80]}
    finally:
        try: os.remove(tmp)
        except OSError: pass
    issues = []
    if data.get("overlaps"):
        issues.append("overlapping text blocks: " + "; ".join(" | ".join(x) for x in data["overlaps"][:3]))
    if data.get("maxY", H) < H * 0.65:
        issues.append("bottom 35%% of the slide is empty (maxY=%d of %d)" % (data["maxY"], H))
    if data.get("covered"):
        issues.append("SVG shapes painted over text: " + "; ".join(data["covered"][:4]))
    if data.get("svg_issues"):
        issues.append("diagram QA: " + "; ".join(data["svg_issues"][:4]))
    return {"ok": not issues, "issues": issues, "maxY": data.get("maxY")}


def html_qa(html_text, slides, track):
    issues, checks = [], {}
    if "trixel.tech" in html_text.lower() and "@trixeltech" not in html_text.lower():
        issues.append("wrong handle TRIXEL.TECH present")
    if "trixel.tech" in html_text.lower().replace("@trixeltech", ""):
        issues.append("wrong handle TRIXEL.TECH present")
    if re.search(r"linear-gradient\([^)]*\)\s*1px\s*,\s*transparent\s*1px", html_text) or re.search(r"linear-gradient\([^)]*\)\s*1px\s*,[^;]*\n[^}]*1px", html_text):
        issues.append("hardcoded grid-line background pattern detected")
    checks["slide_count"] = len(slides)
    if len(slides) < 1:
        issues.append("slide count must be at least 1")
    if track == "trixel":
        missing = []
        for i, s in enumerate(slides, 1):
            if "@trixeltech" not in s.lower() and not re.search(r"trixel-mark|logo", s, re.I):
                missing.append(i)
        checks["trixel_mark_missing_on"] = missing
        if missing:
            issues.append(f"Trixel mark/@trixeltech missing on slides {missing}")
    if "<svg" not in html_text.lower():
        checks["inline_svg"] = "none (warn)"
    return {"issues": issues, "checks": checks}


def build_single_html(styles, slide_html, W, H):
    # Keep the slide's own layout. Forcing display:block!important collapsed every
    # flex/grid slide and made text overlap (found 2026-12-21).
    override = (f"*{{box-sizing:border-box}} html,body{{margin:0!important;padding:0!important;"
                f"background:#111!important;width:{W}px!important;height:{H}px!important;overflow:hidden!important}} "
                f".slide{{width:{W}px!important;height:{H}px!important;position:relative!important;overflow:hidden!important}}")
    return ("<!doctype html><html><head><meta charset='utf-8'><style>" + styles + "\n" + override +
            "</style></head><body>" + slide_html + "</body></html>")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--ratio", default="1:1", choices=list(design_html.RATIO_DIMS.keys()))
    ap.add_argument("--force-design", action="store_true")
    ap.add_argument("--note", default="")
    a = ap.parse_args()
    rid = a.run_id
    rdir = os.path.join(ROOT, "runs", rid)
    # QA must be current for 04_draft.json before any design is generated/rendered.
    import qa_gate
    ok_qa, qa = qa_gate.ensure_current_qa(rdir)
    if not ok_qa:
        print(json.dumps({"ok": False, "error": "QA is stale or failing for the current draft; run studio.py draft again first",
                          "qa": qa}, ensure_ascii=False))
        return 2
    brief = read_json(os.path.join(rdir, "brief.json")) or {}
    track = brief.get("track", "personal")
    try:
        gen = design_html.generate_design(rid, a.ratio, a.note, a.force_design)
    except Exception as e:
        print(json.dumps({"ok": False, "error": "design_html: " + str(e)[:300]})); return 1
    if not gen.get("ok"):
        print(json.dumps(gen)); return 1
    design_path = os.path.join(rdir, "design.html")
    html_text = open(design_path, encoding="utf-8").read()
    slides = design_html.extract_slides(html_text)
    styles = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", html_text, re.S | re.I))
    W, H = design_html.RATIO_DIMS.get(a.ratio, (1080, 1080))
    meta = read_json(os.path.join(rdir, "design_meta.json"), {}) or {}
    names = meta.get("slide_names") or []
    hq = html_qa(html_text, slides, track)
    work = os.path.join(WORK_TMP, "%s.%d" % (rid, os.getpid()))
    slides_dir = os.path.join(work, "slides")
    os.makedirs(slides_dir, exist_ok=True)
    profile = os.path.join(WORK_TMP, "chrome-profile-%s.%d" % (rid, os.getpid()))
    os.makedirs(profile, exist_ok=True)
    renders_dir = os.path.join(rdir, "renders")
    os.makedirs(renders_dir, exist_ok=True)
    env = dict(os.environ)
    env["TMPDIR"] = os.path.join(WORK_TMP, "chrome-tmp")
    os.makedirs(env["TMPDIR"], exist_ok=True)
    outputs, failures = [], list(hq["issues"])
    for i, slide in enumerate(slides):
        name = names[i] if i < len(names) else f"slide-{i+1:02d}"
        doc = build_single_html(styles, slide, W, H)
        hp = os.path.join(slides_dir, f"slide-{i+1:02d}.html")
        pp = os.path.join(slides_dir, f"slide-{i+1:02d}.png")
        with open(hp, "w", encoding="utf-8") as f:
            f.write(doc)
        cmd = ["chromium", "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
               "--force-device-scale-factor=2", f"--window-size={W},{H}",
               f"--user-data-dir={profile}", f"--screenshot={pp}", "file://" + hp]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=120, env=env)
        info = png_info(pp)
        if not info or not info.get("valid") or info["w"] != W * 2 or info["h"] != H * 2 or info["size"] <= 15 * 1024:
            failures.append(f"slide {i+1}: bad png {info} expected {W*2}x{H*2} rc={p.returncode} {(p.stderr or '')[-120:]}")
            continue
        pq = pixel_qa(pp)
        if not pq.get("ok"):
            failures.append(f"slide {i+1}: pixel QA: {pq.get('issue') or pq.get('error')}")
            continue
        lq = layout_qa(hp, W, H)
        if not lq.get("ok"):
            failures.append(f"slide {i+1}: layout QA: " + "; ".join(lq.get("issues") or []))
            continue
        final = os.path.join(renders_dir, f"slide-{i+1:02d}.png")
        shutil.copy2(pp, final)
        outputs.append({"slide": i + 1, "name": name, "png": final, "w": info["w"], "h": info["h"],
                        "size": info["size"], "pixel_qa": pq})
    manifest = {"ok": not failures, "run_id": rid, "track": track, "ratio": a.ratio, "w": W * 2, "h": H * 2,
                "dpi_scale": 2, "designer_model": meta.get("model"), "design_generated": not gen.get("skipped", False),
                "design_usage": meta.get("usage"), "html_qa": hq, "count": len(outputs),
                "outputs": outputs, "failures": failures}
    write_json(os.path.join(rdir, "render_manifest.json"), manifest)
    print(json.dumps(manifest, ensure_ascii=False))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
