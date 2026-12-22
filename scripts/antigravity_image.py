#!/usr/bin/env python3
"""antigravity_image.py - generate a slide image via Antigravity, token-cheap.

Usage:
  antigravity_image.py --run-id ID --prompt "..." [--out NAME.png] [--model SLUG]
  antigravity_image.py probe

Why token-cheap: a normal run never calls this. It only runs when a brief
explicitly asks for an image (--image "<brief>"), sends ONE short print-mode
prompt, and asks for ONE file written into runs/<id>/input/. No conversation
history, no tools loop, no retries. The image joins the normal input_image_paths
lane that design_html already feeds to the art director as a cover crop.

Honesty rule: this Antigravity install currently exposes only text models
(gemini-helium / gemini-4-hydrogen). Until an image model slug is configured
in config/models.yaml (antigravity_image.model), this lane fails closed with
a clear error instead of burning tokens or pretending an image exists.

Exit codes: 0 ok, 1 no image model configured, 2 generation failed.
"""
import argparse, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from state_lib import read_json  # noqa: E402

BIN_CANDIDATES = [
    os.path.expanduser("~/.t3/tools/antigravity-acp/linux-x64/versions/eeaee801572073a8fa8c1b9faaac62fd2d7e9b76e8b9bd27d5f14707cfa5c64e/antigravity"),
    "antigravity",
]


def _config():
    cfg = {}
    try:
        import router
        full = router._load()
        cfg = (full.get("providers") or {}).get("antigravity_image") or {}
    except Exception:
        pass
    return cfg


def find_bin():
    for c in BIN_CANDIDATES:
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
        if "/" not in c:
            from shutil import which
            w = which(c)
            if w:
                return w
    return None


def configured_model():
    return (_config().get("model") or "").strip()


def probe():
    b = find_bin()
    return {"bin": b, "model": configured_model() or None, "ready": bool(b and configured_model())}


def generate(run_id, prompt, out_name="", model=""):
    cfg_model = configured_model()
    model = (model or cfg_model).strip()
    if not cfg_model:
        return {"ok": False, "code": 1,
                "error": "no Antigravity image model configured (config/models.yaml antigravity_image.model); "
                         "refusing to spend tokens on a text model"}
    if not model:
        model = cfg_model
    b = find_bin()
    if not b:
        return {"ok": False, "code": 1, "error": "antigravity binary not found"}
    rdir = os.path.join(ROOT, "runs", run_id)
    idir = os.path.join(rdir, "input")
    os.makedirs(idir, exist_ok=True)
    out_name = out_name or "generated-1.png"
    out_path = os.path.join(idir, out_name)
    # One short prompt, one file. Print mode, no tools discussion, no history.
    instruction = (
        "Generate exactly one image and save it to %s . "
        "Prompt: %s . Output only the saved file path, nothing else."
        % (out_path, prompt[:500]))
    if os.path.isfile(out_path):
        try: os.remove(out_path)
        except OSError: pass
    # --print takes its prompt as --print=... (verified against this binary).
    cmd = [b, "--effort", "low", "--dangerously-skip-permissions", "--print=" + instruction]
    if model:
        cmd.insert(1, "--model")
        cmd.insert(2, model)
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=240, cwd=ROOT)
    except Exception as e:
        return {"ok": False, "code": 2, "error": str(e)[:300]}
    if p.returncode == 0 and os.path.isfile(out_path) and os.path.getsize(out_path) > 0:
        return {"ok": True, "path": out_path, "model": model,
                "stdout_tail": (p.stdout or "")[-200:]}
    return {"ok": False, "code": 2,
            "error": "antigravity did not write %s (rc=%s): %s" % (out_name, p.returncode, (p.stderr or p.stdout or "")[-300:])}


def main():
    ap = argparse.ArgumentParser(description="Generate a slide image via Antigravity (opt-in, token-cheap)")
    ap.add_argument("--run-id", default="")
    ap.add_argument("--prompt", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--model", default="")
    ap.add_argument("probe", nargs="?", default="")
    a = ap.parse_args()
    if a.probe == "probe" or not a.run_id:
        print(json.dumps(probe())); return 0
    r = generate(a.run_id, a.prompt, a.out, a.model)
    print(json.dumps(r))
    return 0 if r.get("ok") else int(r.get("code", 2))


if __name__ == "__main__":
    sys.exit(main())
