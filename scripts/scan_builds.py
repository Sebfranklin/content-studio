#!/usr/bin/env python3
"""scan_builds.py - zero-token weekly git scan of active repos.

Usage: scan_builds.py [--days 7] [--json]
Outputs compact JSON of commits shipped since N days ago.
Exit 0 ok, 1 error.
"""
import argparse, json, os, subprocess, sys
from datetime import datetime, timezone

REPOS = {
    "videen": "/data/home/videen",
    "gospel": "/data/home/gospel",
    "gospel-ui": "/data/home/gospel-ui",
    # The pre-split monorepo. Still scanned while it exists, because it still
    # has commits; its two halves now live in content-studio and trixel-leads.
    "workflow": "/data/home/workflow",
    "content-studio": "/data/home/content-studio",
    "trixel-leads": "/data/home/trixel-leads",
    "trixelleads": "/data/home/trixelleads",
    "theimeldabrand": "/data/home/theimeldabrand",
    "your-setup": "/data/home/your-setup",
    "drex-browser": "/data/home/drex-browser",
    "spm-site": "/data/home/spm-site",
}


def scan(name, path, days):
    if not os.path.isdir(os.path.join(path, ".git")):
        return {"repo": name, "path": path, "error": "not a git repo", "count": 0, "commits": []}
    try:
        out = subprocess.run(
            ["git", "-C", path, "log", f"--since={days} days ago", "--oneline", "--no-decorate"],
            capture_output=True, text=True, timeout=20,
        )
        if out.returncode != 0:
            return {"repo": name, "path": path, "error": out.stderr.strip()[:200], "count": 0, "commits": []}
        commits = [{"hash": l.split(" ", 1)[0], "subject": l.split(" ", 1)[1] if " " in l else ""}
                   for l in out.stdout.splitlines() if l.strip()]
        return {"repo": name, "path": path, "count": len(commits), "commits": commits}
    except Exception as e:
        return {"repo": name, "path": path, "error": str(e), "count": 0, "commits": []}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--json", action="store_true", help="raw json (same as default)")
    a = ap.parse_args()
    results = [scan(n, p, a.days) for n, p in REPOS.items()]
    total = sum(r["count"] for r in results)
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "window_days": a.days,
        "total_commits": total,
        "repos": [r for r in results if r["count"] or "error" in r],
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
