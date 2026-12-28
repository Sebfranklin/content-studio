#!/usr/bin/env python3
"""research.py - fetch research facts from a provider ladder (no AI calls).

Usage:
  research.py --topic "AI and Christianity" [--dry-run] [--run-id ID]
  research.py --topic "..." --provider tinyfish,exa    # order matters, first that answers wins
  research.py --run-id ID --external-facts facts.json  # a driving agent supplies the rows
  research.py --topic "..." --fetch 4                  # open the top 4 URLs (tinyfish /free/fetch)

Providers live in the same ladder idea as model routes: `tinyfish` (free, default),
`exa` (paid, optional), and `monid` for platform signal. Every provider returns the
same row shape -- {title, url, snippet, date} -- so QA and the fact checker never
learn a vendor's name. Output: runs/<run-id>/02_facts.json.
Exit 0 ok/dry-run, 1 failure.
"""
import argparse, json, os, subprocess, sys, urllib.request, urllib.error
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, "scripts")
CONFIG = os.path.join(ROOT, "config", "models.yaml")
DEFAULT_PROVIDERS = ["tinyfish", "exa"]


def _env_paths():
    """The shared secret files, so a key in either one is found (state_lib rule)."""
    return [os.environ.get("DSH_ENV", os.path.expanduser("~/.dsh/.env")),
            os.path.expanduser("~/.dsh/.credentials.yaml")]


def provider_ladder():
    """Providers to try, in order: RESEARCH_PROVIDERS, else the YAML row, else default."""
    raw = os.environ.get("RESEARCH_PROVIDERS", "").strip()
    if not raw:
        try:
            import router
            row = router.resolve("research")
            raw = str(row.get("providers") or row.get("provider") or "")
        except Exception:
            raw = ""
    names = [n.strip() for n in raw.replace(" ", ",").split(",") if n.strip()]
    return names or list(DEFAULT_PROVIDERS)


def read_env(name):
    v = os.environ.get(name)
    if v:
        return v
    import re as _re
    for path in _env_paths():
        if not os.path.exists(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("export "):
                        line = line[7:].strip()
                    m = _re.match(r"^" + _re.escape(name) + r"\s*[:=]\s*(.+)$", line)
                    if m:
                        return m.group(1).strip().strip('"').strip("'")
        except OSError:
            continue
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


def _row(item, provider=None):
    """One normalised fact row. Every provider lands here, so callers see one shape."""
    if not isinstance(item, dict):
        return None
    url = item.get("url") or item.get("link") or ""
    if not str(url).startswith("http"):
        return None
    return {"title": (item.get("title") or item.get("site_name") or "")[:200],
            "url": url,
            "snippet": (item.get("snippet") or item.get("text") or item.get("description") or "")[:300],
            "date": item.get("date") or item.get("publishedDate") or item.get("published_date") or ""}


def tinyfish_search(query, num=8):
    """TinyFish free web search through the monid CLI. Same call the leads path uses."""
    from shutil import which
    if not which("monid"):
        raise RuntimeError("monid CLI missing (TinyFish goes through it)")
    payload = {"query": query, "language": "en"}
    p = subprocess.run(["monid", "run", "-p", "tinyfish", "-e", "/free/search",
                        "--query", json.dumps(payload), "-j"],
                       capture_output=True, text=True, timeout=60)
    if p.returncode != 0:
        raise RuntimeError("tinyfish search failed: " + (p.stderr or p.stdout or "")[-200:])
    data = json.loads(p.stdout or "{}")
    out = data.get("output") or {}
    results = out.get("results") if isinstance(out, dict) else []
    rows = [_row(it, "tinyfish") for it in (results or [])]
    return [r for r in rows if r][:num]


def tinyfish_fetch(urls):
    """TinyFish /free/fetch: clean page text for the top URLs, so a quote is read, not guessed."""
    from shutil import which
    if not which("monid") or not urls:
        return {}
    # urls is a BODY field: passing it with --query fails VALIDATION_FAILED (probed 2026-12-27).
    p = subprocess.run(["monid", "run", "-p", "tinyfish", "-e", "/free/fetch",
                        "-i", json.dumps({"urls": urls[:10]}), "-j"],
                       capture_output=True, text=True, timeout=180)
    if p.returncode != 0:
        raise RuntimeError("tinyfish fetch failed: " + (p.stderr or p.stdout or "")[-200:])
    try:
        data = json.loads(p.stdout or "{}")
    except Exception:
        raise RuntimeError("tinyfish fetch returned unreadable JSON")
    out = data.get("output") or {}
    pages = out.get("results") if isinstance(out, dict) else []
    got = {}
    for item in pages or []:
        if isinstance(item, dict) and item.get("url"):
            got[item["url"]] = {"text": str(item.get("text") or item.get("content") or "")[:4000],
                                "date": item.get("published_date") or "",
                                "title": item.get("title") or ""}
    return got


def provider_rows(name, topic):
    """Ask one provider for fact rows, or raise with a reason a human can act on."""
    if name == "tinyfish":
        return tinyfish_search(topic)
    if name == "exa":
        key = read_env("EXA_API_KEY")
        if not key:
            raise RuntimeError("EXA_API_KEY missing")
        rows = []
        for kind in ("keywords", "news", "quotes"):
            rows += [_row(it, "exa") for it in exa_search(key, topic, kind, num=4)]
        return [r for r in rows if r][:12]
    raise RuntimeError("unknown provider " + name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", default="")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--run-id", default="")
    ap.add_argument("--provider", default="", help="comma list, tried in order; default tinyfish,exa")
    ap.add_argument("--external-facts", default="", help="JSON file of rows a driving agent gathered; skips every provider")
    ap.add_argument("--fetch", type=int, default=0, help="open the top N URLs with tinyfish /free/fetch")
    a = ap.parse_args()
    now = datetime.now(timezone.utc)
    run_id = a.run_id or now.strftime("%Y%m%d-%H%M%S")
    run_dir = os.path.join(ROOT, "runs", run_id)
    os.makedirs(run_dir, exist_ok=True)
    out_path = os.path.join(run_dir, "02_facts.json")

    ladder = [n.strip() for n in (a.provider or "").replace(" ", ",").split(",") if n.strip()] or provider_ladder()
    facts = {"run_id": run_id, "topic": a.topic,
             "generated_at": now.isoformat(timespec="seconds"),
             "dry_run": a.dry_run,
             "providers": ladder,
             "tinyfish": [],
             "exa": {"keyword": [], "news": [], "quotes": []},
             "monid": {"discover_query": "tiktok youtube reddit outlier posts transcripts comments", "candidates": []}}

    # External lane: the driving agent already gathered rows. No provider is called,
    # so any harness or model can run research without this file knowing its vendor.
    if a.external_facts:
        try:
            with open(a.external_facts, encoding="utf-8") as f:
                supplied = json.load(f)
        except Exception as e:
            print(json.dumps({"ok": False, "error": "cannot read --external-facts: " + str(e)[:160]})); return 1
        rows = supplied.get("tinyfish") or supplied.get("facts") or supplied.get("rows") if isinstance(supplied, dict) else supplied
        rows = [dict(r, provider=r.get("provider") or "external") for r in (rows or []) if isinstance(r, dict)]
        facts["tinyfish"] = [r for r in rows if str(r.get("url", "")).startswith("http")]
        facts["external"] = True
        facts["source_count"] = len(facts["tinyfish"])
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(facts, f, ensure_ascii=False, indent=2)
        print(json.dumps({"ok": bool(facts["tinyfish"]), "external": True, "output": out_path,
                          "source_count": facts["source_count"]}))
        return 0 if facts["tinyfish"] else 1

    if a.dry_run:
        facts["note"] = "dry run: no network calls, no quota spent"
        facts["required_env"] = {"TINYFISH_API_KEY": bool(read_env("TINYFISH_API_KEY")),
                                 "EXA_API_KEY": bool(read_env("EXA_API_KEY")),
                                 "monid": bool(shutil_which("monid"))}
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(facts, f, ensure_ascii=False, indent=2)
        print(json.dumps({"ok": True, "dry_run": True, "output": out_path,
                          "providers": ladder, "required_env": facts["required_env"]}, indent=2))
        return 0

    errors, used = [], []
    topic = a.topic or (read_json_topic(run_dir))
    for name in ladder:
        try:
            rows = provider_rows(name, topic)
        except Exception as e:
            errors.append(name + ": " + str(e)[:160])
            continue
        if rows:
            if name == "tinyfish":
                facts["tinyfish"] = rows
            elif name == "exa":
                facts["exa"]["keyword"] = rows
            used.append(name)
            break
        errors.append(name + ": answered with zero rows")

    if a.fetch and facts["tinyfish"]:
        wanted = max(1, a.fetch)
        if wanted > 10:
            errors.append("fetch: the provider caps a call at 10 URLs, so %d of %d were fetched"
                          % (10, wanted))
        try:
            pages = tinyfish_fetch([r["url"] for r in facts["tinyfish"][:min(wanted, 10)]])
        except Exception as e:
            errors.append("fetch: " + str(e)[:160])
            pages = {}
        for r in facts["tinyfish"]:
            page = pages.get(r["url"])
            if page:
                r["page_text"] = page["text"]
                if not r.get("date") and page.get("date"):
                    r["date"] = page["date"]
                if not r.get("title") and page.get("title"):
                    r["title"] = page["title"][:200]
        facts["fetched"] = len(pages)

    if shutil_which("monid"):
        try:
            facts["monid"] = {"discover_query": facts["monid"]["discover_query"], **monid_discover()}
        except Exception as e:
            errors.append("monid discover: " + str(e)[:120])
    else:
        errors.append("monid CLI missing (tinyfish and platform search need it)")

    facts["used_providers"] = used
    facts["source_count"] = len(facts["tinyfish"]) + sum(len(v or []) for v in (facts.get("exa") or {}).values() if isinstance(v, list))
    if not used:
        facts["errors"] = errors
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(facts, f, ensure_ascii=False, indent=2)
    print(json.dumps({"ok": bool(used), "output": out_path, "used_providers": used,
                      "source_count": facts["source_count"], "fetched": facts.get("fetched", 0),
                      "errors": errors}))
    return 0 if used else 1


def read_json_topic(run_dir):
    """Fall back to the brief's idea when --topic is not repeated."""
    try:
        with open(os.path.join(run_dir, "brief.json"), encoding="utf-8") as f:
            return (json.load(f).get("idea") or "")[:500]
    except Exception:
        return ""


def shutil_which(cmd):
    from shutil import which
    return which(cmd)


if __name__ == "__main__":
    sys.exit(main())
