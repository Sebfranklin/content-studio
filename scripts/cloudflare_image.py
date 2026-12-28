#!/usr/bin/env python3
"""cloudflare_image.py - generate one slide picture through Cloudflare Workers AI.

Usage:
  cloudflare_image.py --run-id ID --prompt "..." [--out NAME.png] [--model @cf/...]
  cloudflare_image.py probe

Why: Google Flow is the default picture route and the agent drives it with the
google-flow skill. This file is the ON-DEMAND route: it runs only when a brief
passes --image "<brief>", so a standing deck never spends image credits.

Model comes from config/models.yaml (`cloudflare_image.model`), key from
CLOUDFLARE_WORKERS_AI_TOKEN, account id from CLOUDFLARE_ACCOUNT_ID or the
`account_id` row in the same block. One request, one file, no retries.

Verified live 2026-12-27: @cf/black-forest-labs/flux-1-schnell returned a
1024x1024 JPEG in about one second.

Exit codes: 0 ok, 1 not configured (no model/account/key), 2 generation failed.
"""
import argparse, base64, json, os, sys, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from state_lib import read_json, env as read_env  # noqa: E402

DEFAULT_MODEL = "@cf/black-forest-labs/flux-1-schnell"


def _config():
    """The cloudflare_image block from config/models.yaml (empty dict if absent)."""
    try:
        import router
        return (router._load().get("providers") or {}).get("cloudflare_image") or {}
    except Exception:
        return {}


def configured_model():
    return (_config().get("model") or "").strip()


def _account_id():
    """CLOUDFLARE_ACCOUNT_ID, else the account_id row in the config block."""
    return (read_env("CLOUDFLARE_ACCOUNT_ID") or _config().get("account_id") or "").strip()


def _key():
    return (read_env(_config().get("api_key_env") or "CLOUDFLARE_WORKERS_AI_TOKEN") or "").strip()


def probe():
    model = configured_model()
    return {"model": model or None, "account_id": bool(_account_id()), "key": bool(_key()),
            "ready": bool(model and _account_id() and _key())}


def generate(run_id, prompt, out_name="", model=""):
    """One picture, one file. Returns {"ok":bool, "path":.., "model":..} or an error."""
    cfg_model = configured_model().strip()
    model = (model or cfg_model or "").strip()
    acct, key = _account_id(), _key()
    if not model:
        return {"ok": False, "code": 1,
                "error": "no Cloudflare image model configured (config/models.yaml cloudflare_image.model)"}
    if not acct:
        return {"ok": False, "code": 1,
                "error": "CLOUDFLARE_ACCOUNT_ID is unset (or cloudflare_image.account_id in config/models.yaml)"}
    if not key:
        return {"ok": False, "code": 1,
                "error": "the Workers AI token is unset (CLOUDFLARE_WORKERS_AI_TOKEN)"}

    idir = os.path.join(ROOT, "runs", run_id, "input")
    os.makedirs(idir, exist_ok=True)
    out_name = out_name or "generated-1.png"
    out_path = os.path.join(idir, out_name)

    url = ("https://api.cloudflare.com/client/v4/accounts/" + acct
           + "/ai/run/" + model.lstrip("/"))
    body = json.dumps({"prompt": prompt[:2000], "steps": 4}).encode()
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as response:
            raw = response.read()
    except urllib.error.HTTPError as err:
        return {"ok": False, "code": 2,
                "error": "HTTP %d from Workers AI: %s" % (err.code, err.read()[:200].decode("utf-8", "replace"))}
    except Exception as err:
        return {"ok": False, "code": 2, "error": "call failed: " + str(err)[:200]}

    # Workers AI answers {"result": {"image": "<base64>"}} for image models, and
    # returns the picture bytes directly for the binary ones. Accept both.
    data = b""
    try:
        payload = json.loads(raw.decode("utf-8"))
        b64 = (payload.get("result") or {}).get("image") or ""
        if b64:
            data = base64.b64decode(b64)
    except Exception:
        data = raw
    if not data:
        return {"ok": False, "code": 2, "error": "Workers AI answered with no picture bytes"}
    with open(out_path, "wb") as handle:
        handle.write(data)
    return {"ok": True, "path": out_path, "model": model, "bytes": len(data)}


def main():
    ap = argparse.ArgumentParser(description="One slide picture through Cloudflare Workers AI (on demand only)")
    ap.add_argument("--run-id", default="")
    ap.add_argument("--prompt", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--model", default="")
    ap.add_argument("probe", nargs="?", default="")
    a = ap.parse_args()
    if a.probe == "probe" or not a.run_id:
        print(json.dumps(probe())); return 0
    result = generate(a.run_id, a.prompt, a.out, a.model)
    print(json.dumps(result))
    return 0 if result.get("ok") else int(result.get("code", 2))


if __name__ == "__main__":
    sys.exit(main())
