#!/usr/bin/env python3
"""research.py - fetch research facts via Exa HTTP + Monid CLI (no AI calls).

Usage: research.py --topic "AI and Christianity" [--dry-run] [--run-id ID]
Outputs runs/<run-id>/02_facts.json compactly.
Exit 0 ok/dry-run, 1 failure.
"""
import argparse, json, os, subprocess, sys, urllib.request, urllib.error
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.expanduser("~/.dsh/.env")


def read_env(name):
    v = os.environ.get(name)
    if v:
        return v
    if not os.path.exists(ENV_PATH):
        return None
    try:
        with open(ENV_PATH, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("export "):
                    line = line[7:].strip()
                if line.startswith(name + "="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        return None
    return None


def exa_search(api_key, query, kind, num=5):
    body = {"query": query, "numResults": num, "type": "auto", "contents": {"text": {"maxCharacters": 500}}}
    if kind == "news":
        body["category"] = "news"
    if kind == "quotes":
        body["query"] = f'"{query}" quote'
    req = urllib.request.Request(
        "https://api.exa.ai/search",
        data=json.dumps(body).encode(),
        headers={"x-api-key": api_key, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as r:
        data = json.loads(r.read().decode())
    out = []
    for item in data.get("results", []):
        out.append({
            "title": item.get("title", ""),
            "url": item.get("url", ""),
            "date": item.get("publishedDate") or item.get("published_date") or "",
            "snippet": (item.get("text") or item.get("summary") or "")[:300],
        })
    return out


def monid_discover():
    try:
        p = subprocess.run(["monid", "discover", "-q", "tiktok youtube reddit outlier posts transcripts comments",
                            "-l", "5", "-t", "free", "-j"], capture_output=True, text=True, timeout=60)
        if p.returncode != 0:
            return {"error": (p.stderr or p.stdout).strip()[:300]}
        data = json.loads(p.stdout)
        items = data if isinstance(data, list) else data.get("results") or data.get("endpoints") or []
        return {"candidates": [{"provider": i.get("provider"), "endpoint": i.get("endpoint") or i.get("name"),
                                "description": (i.get("description") or "")[:120]} for i in items[:5]]}
    except Exception as e:
        return {"error": str(e)[:300]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--run-id", default="")
    a = ap.parse_args()
    now = datetime.now(timezone.utc)
    run_id = a.run_id or now.strftime("%Y%m%d-%H%M%S")
    run_dir = os.path.join(ROOT, "runs", run_id)
    os.makedirs(run_dir, exist_ok=True)

    queries = {
        "keywords": a.topic,
        "news": a.topic,
        "quotes": a.topic,
    }
    facts = {
        "run_id": run_id,
        "topic": a.topic,
        "generated_at": now.isoformat(timespec="seconds"),
        "dry_run": a.dry_run,
        "exa": {"queries": queries, "keywords": [], "news": [], "quotes": []},
        "monid": {"discover_query": "tiktok youtube reddit outlier posts transcripts comments",
                  "candidates": []},
    }

    if a.dry_run:
        facts["note"] = "dry run: no network calls, no quota spent"
        facts["required_env"] = {"EXA_API_KEY": bool(read_env("EXA_API_KEY")), "monid": bool(shutil_which("monid"))}
        out_path = os.path.join(run_dir, "02_facts.json")
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(facts, f, ensure_ascii=False, indent=2)
        print(json.dumps({"ok": True, "dry_run": True, "output": out_path, "exa_key_present": facts["required_env"]["EXA_API_KEY"], "monid_present": facts["required_env"]["monid"]}))
        return 0

    errors = []
    api_key = read_env("EXA_API_KEY")
    if not api_key:
        errors.append("EXA_API_KEY missing")
    else:
        for kind in ("keywords", "news", "quotes"):
            try:
                facts["exa"][kind] = exa_search(api_key, queries[kind], kind, num=4)
            except Exception as e:
                errors.append(f"exa {kind}: {e}")
    if shutil_which("monid"):
        facts["monid"] = {"discover_query": facts["monid"]["discover_query"], **monid_discover()}
    else:
        errors.append("monid CLI missing")

    if errors:
        facts["errors"] = errors
    out_path = os.path.join(run_dir, "02_facts.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(facts, f, ensure_ascii=False, indent=2)
    print(json.dumps({"ok": not errors, "output": out_path, "errors": errors}))
    return 0 if not errors else 1


def shutil_which(cmd):
    from shutil import which
    return which(cmd)


if __name__ == "__main__":
    sys.exit(main())
