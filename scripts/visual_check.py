#!/usr/bin/env python3
"""visual_check.py - run Cactus Mirage on shot images and compare to spoken lines.

Usage:
  visual_check.py --run-id RUN_ID [--critic] [--limit N] [--out name]

Why: the picture-meaning critic needs what is actually in each image. Mirage
(51M local vision model) gives a local, free scene/object/text/reasoning
summary per unique shot image; the optional critic pass asks the text critic
to flag clear mismatches against the spoken line.
Writes shorts/mirage_visual.json and shorts/visual_report.md; with --critic
also shorts/visual_critic.txt.
Exit 0 ok, 2 missing inputs.
"""
import argparse, json, os, re, sys
from collections import OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

def ensure_cactus():
    try:
        import cactus  # noqa: F401
        return cactus
    except Exception:
        venv_py = os.path.expanduser("~/.venvs/cactus/bin/python")
        if os.path.isfile(venv_py) and os.path.realpath(sys.prefix) != os.path.realpath(os.path.dirname(os.path.dirname(venv_py))):
            os.execv(venv_py, [venv_py, os.path.abspath(__file__)] + sys.argv[1:])
        raise SystemExit("cactus package missing; install with: python3 -m venv ~/.venvs/cactus && ~/.venvs/cactus/bin/pip install cactus-compute")

def strip_masks(o):
    if isinstance(o, dict):
        return {k: strip_masks(v) for k, v in o.items() if k not in ("mask", "masks")}
    if isinstance(o, list):
        return [strip_masks(x) for x in o]
    return o

def compact(out):
    objs = []
    seen = set()
    for o in out.get("objects") or []:
        n = str(o.get("name") or "").strip()
        if n and n.lower() not in seen:
            seen.add(n.lower()); objs.append(n)
    sc = out.get("scene") or {}
    setting = ", ".join(str(sc.get(k)) for k in ("setting", "time_of_day", "atmosphere", "style") if sc.get(k))
    txt = out.get("text")
    if isinstance(txt, list):
        txt = "; ".join(str(t.get("text", t)) if isinstance(t, dict) else str(t) for t in txt)[:200]
    reasoning = str(out.get("reasoning") or "")[:300]
    return {"setting": setting, "objects": objs[:14], "text": str(txt or "")[:200], "reasoning": reasoning}

def check_local_attachments(paths, min_bytes=1024):
    """Prove each local image really is a readable picture before it is attached.

    Uploaded is not attached and a path is not a picture: this checks the file
    exists, has bytes, and ffprobe decodes an image stream out of it. Every caller
    that mentions a local image (render scenes, the stickman reference) goes
    through here so there is one answer to "is that actually an image?".

    Returns {ok, checked, bad:[{path, why}]}.
    """
    import subprocess
    bad = []
    checked = 0
    for p in paths:
        checked += 1
        if not p or not os.path.isfile(p):
            bad.append({"path": str(p), "why": "missing"})
            continue
        size = os.path.getsize(p)
        if size < min_bytes:
            bad.append({"path": str(p), "why": "only %d bytes" % size})
            continue
        try:
            out = subprocess.run(
                ["ffprobe", "-v", "error", "-select_streams", "v:0",
                 "-show_entries", "stream=width,height", "-of", "json", p],
                capture_output=True, text=True, timeout=30)
            if out.returncode != 0:
                bad.append({"path": str(p), "why": "not decodable: " + (out.stderr or "")[:100]})
                continue
            streams = (json.loads(out.stdout or "{}") or {}).get("streams") or []
            if not streams or not streams[0].get("width"):
                bad.append({"path": str(p), "why": "no image stream"})
        except Exception as e:
            bad.append({"path": str(p), "why": str(e)[:120]})
    return {"ok": not bad, "checked": checked, "bad": bad}


def sail_critic(prompt, timeout=180):
    import urllib.request
    body = json.dumps({"model": "deepseek-v4.1-flash-asap", "messages": [{"role": "user", "content": prompt}],
                       "temperature": 0.1, "max_tokens": 2200, "reasoning_effort": "low"}).encode()
    req = urllib.request.Request("http://127.0.0.1:4141/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    out = json.load(urllib.request.urlopen(req, timeout=timeout))
    return out["choices"][0]["message"].get("content") or ""

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default="", help="run id, or empty with --attachments")
    ap.add_argument("--critic", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default="visual")
    ap.add_argument("--attachments", nargs="*", default=[],
                    help="only prove these local images are readable, then exit")
    a = ap.parse_args()
    if a.attachments:
        res = check_local_attachments(a.attachments)
        print(json.dumps(res, indent=1))
        return 0 if res["ok"] else 2
    rdir = os.path.join(ROOT, "runs", a.run_id)
    seg_path = os.path.join(rdir, "shorts", "segments_fast.json")
    al_path = os.path.join(rdir, "shorts", "aligned_fast.json")
    if not os.path.isfile(seg_path):
        print(json.dumps({"ok": False, "error": "missing segments_fast.json"})); return 2
    segs = json.load(open(seg_path))
    aligned = json.load(open(al_path)) if os.path.isfile(al_path) else []
    if a.limit: segs = segs[:a.limit]
    cactus = ensure_cactus()
    model = cactus.Mirage()
    cache_path = os.path.join(rdir, "shorts", "mirage_visual.json")
    cache = {}
    if os.path.isfile(cache_path):
        try: cache = json.load(open(cache_path))
        except Exception: cache = {}
    rows = []
    for s in segs:
        asset = str(s.get("asset")).zfill(2)
        img = os.path.join(rdir, "shorts", "images", f"scene-{asset}.jpg")
        if asset not in cache and os.path.isfile(img):
            try:
                cache[asset] = compact(strip_masks(model.describe(img)))
            except Exception as e:
                cache[asset] = {"error": str(e)[:160]}
        c = cache.get(asset, {})
        line = " ".join(w.get("word", "") for w in aligned
                        if w.get("start", -1) >= s["start"] - 0.01 and w.get("start", -1) < s["end"] - 0.01)
        rows.append({"shot": s["scene"], "time": f"{s['start']}-{s['end']}", "image": f"scene-{asset}.jpg",
                     "line": line, "mirage": c})
    json.dump(cache, open(os.path.join(rdir, "shorts", "mirage_visual.json"), "w"), indent=1)
    md = ["# Mirage visual report", "", "| # | Image | Spoken line | Mirage setting | Mirage objects | OCR | Mirage reasoning |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        c = r["mirage"]
        md.append(f"| {r['shot']} | {r['image']} | {r['line']} | {c.get('setting','')} | {', '.join(c.get('objects', []))} | {c.get('text','')} | {str(c.get('reasoning','')).replace('|',' ')[:180]} |")
    open(os.path.join(rdir, "shorts", "visual_report.md"), "w").write("\n".join(md) + "\n")
    print(json.dumps({"ok": True, "shots": len(rows), "unique_images": len(cache), "report": "shorts/visual_report.md"}))
    if a.critic:
        chunks = []
        for i in range(0, len(md[4:]), 12):
            part = "\n".join(md[:4] + md[4+i:4+i+12])
            prompt = ("You are a picture-meaning critic. Mirage is a small vision model; its summary may be noisy. "
                      "Read each shot row (spoken line, Mirage setting/objects/OCR/reasoning) and flag only clear mismatches where the picture obviously does not show the spoken line. "
                      "Reply only:\nVERDICT: PASS or FAIL\nMISMATCHES: numbered list of shot numbers with one-line fix, or none\n\n" + part)
            chunks.append(sail_critic(prompt))
        open(os.path.join(rdir, "shorts", "visual_critic.txt"), "w").write("\n\n--- CHUNK ---\n\n".join(chunks) + "\n")
        print("\n".join(chunks)[:1200])
    return 0

if __name__ == "__main__":
    sys.exit(main())
