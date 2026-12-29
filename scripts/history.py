#!/usr/bin/env python3
"""history.py - append/query content history (state/<track>/history.jsonl).

Usage:
  history.py check --track personal --topic "AI and Christianity" --hook "..."
  history.py log --track personal --slot 1 --pillar faith --angle "..." --hook "..." \
      --status suggested|approved|rejected|posted|remix [--reason ...] [--example ...]
      [--metrics '{"views": 0}']

Exit codes: 0 ok/allowed, 2 blocked by 30-day duplicate rule, 1 usage/io error.
"""
import argparse, fcntl, hashlib, json, os, sys, uuid
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATUSES = {"suggested", "approved", "rejected", "posted", "remix"}
IDEA_OVERLAP = 0.5  # share of significant idea-words that makes two ideas the same idea
STOP = set("a an the and or but if then than that this these those of to in on at for with from by as is are was were be been being it its i you he she they we me my your our their his her them us do does did done have has had will would can could should may might must not no nor so very just about into over under again more most some any all each both few many much other such only own same too also out up down off once here there when where why how what which who whom whose".split())


def norm(s):
    return " ".join((s or "").lower().split())


def _significant(text):
    return {w for w in norm(text).split() if len(w) > 2 and w not in STOP}


def append_locked(track, row):
    """Append one history row under an exclusive lock. Safe to call in-process."""
    p = path(track)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    line = json.dumps(row, ensure_ascii=False) + "\n"
    with open(p, "a", encoding="utf-8") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            f.write(line)
            f.flush()
            os.fsync(f.fileno())
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    return p


def dedupe_append_locked(track, row):
    """Check-then-append under ONE lock. Returns (appended, path)."""
    p = path(track)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "a+", encoding="utf-8") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            f.seek(0)
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    old = json.loads(line)
                except Exception:
                    continue
                if old.get("status") == row.get("status") and old.get("reason") == row.get("reason"):
                    return False, p
            f.seek(0, os.SEEK_END)
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush(); os.fsync(f.fileno())
            return True, p
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def h(s):
    return hashlib.sha256(norm(s).encode()).hexdigest()[:16]


def path(track):
    return os.path.join(ROOT, "state", track, "history.jsonl")


def load(track):
    p = path(track)
    rows = []
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        rows.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
    return rows


# The history ledger is hand-logged and chronically thin (3 rows while 70+ run folders
# exist), so a ledger-only check returning "not blocked" proved nothing. Every check also
# scans the run corpus: any brief.json idea that overlaps the query is a possible duplicate
# and must be named, whatever the ledger says. Enforced by round-trip tests below.
CORPUS_DIRS = [
    os.path.join(os.path.expanduser("~"), "content-data", "runs"),
    os.path.join(os.path.dirname(ROOT), "workflow", "content", "runs"),
]
# Same measure as the ledger idea check: share of the QUERY's significant words found in the
# earlier idea. Jaccard against a long brief always undershoots, so containment is the test.
CORPUS_MIN_OVERLAP = IDEA_OVERLAP  # 0.5


def corpus_topics(track=None, exclude_run=""):
    """Idea strings from every run's brief.json, newest first.

    exclude_run: a run's own brief must never count as a duplicate of the draft
    it produced - the draft is derived from that brief, so the self-overlap is
    guaranteed and the check would block every fresh run."""
    out = []
    seen = set()
    for base in CORPUS_DIRS:
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base), reverse=True):
            try:
                d = json.load(open(os.path.join(base, name, "brief.json"), encoding="utf-8"))
            except Exception:
                continue
            idea = (d.get("idea") or "").strip()
            if not idea or idea in seen:
                continue
            if track and d.get("track") and d.get("track") != track:
                continue
            if exclude_run and name == exclude_run:
                continue
            seen.add(idea)
            out.append({"run": name, "idea": idea,
                        "date": (d.get("created_at") or "")[:10],
                        "track": d.get("track") or track})
    return out


def _stem(w):
    w = w.strip('.,:;!?\"\'()')
    for suf in ("es", "s"):
        if w.endswith(suf) and len(w) > 4:
            return w[:-len(suf)]
    return w


def _sig_stemmed(text):
    out = set()
    for w in norm(text).split():
        w = _stem(w)
        if len(w) > 2 and w not in STOP:
            out.add(w)
    return out


def corpus_overlap(topic, hook="", exclude_run=""):
    """Best idea-overlap of topic/hook against the run corpus. Returns list of hits.

    Stemmed so "damages" matches "damage" and "lives" matches "live": without it the
    171a duplicate scored 0.43 against its own brief and sailed through."""
    words = _sig_stemmed((topic or "") + " " + (hook or ""))
    if len(words) < 3:
        return []
    hits = []
    for c in corpus_topics(exclude_run=exclude_run):
        prev = _sig_stemmed(c["idea"])
        if not prev:
            continue
        score = len(words & prev) / float(len(words)) if words else 0.0
        if score >= CORPUS_MIN_OVERLAP:
            hits.append({"run": c["run"], "date": c["date"], "track": c["track"],
                         "overlap": round(score, 2), "idea": c["idea"][:120]})
    return sorted(hits, key=lambda h: -h["overlap"])


def age_days(row, now):
    try:
        d = datetime.fromisoformat(row["date"].replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return (now - d).total_seconds() / 86400
    except Exception:
        return 9999


def cmd_check(a):
    now = datetime.now(timezone.utc)
    rows = load(a.track)
    recent = [r for r in rows if age_days(r, now) <= a.days]
    reasons, matches = [], []
    hook_h = h(a.hook)
    ex_h = h(a.example) if a.example else None
    topic_n = norm(a.topic)

    for r in recent:
        same_hook = norm(r.get("hook")) == norm(a.hook) or r.get("hook_hash") == hook_h
        same_ex = ex_h and r.get("example_hash") == ex_h and r.get("example_hash") not in ("", None)
        if same_hook or same_ex:
            matches.append({"id": r.get("id"), "date": r.get("date"), "status": r.get("status"),
                            "reason": "hook" if same_hook else "example", "topic": r.get("topic", "")})
            reasons.append(f"duplicate {'hook' if same_hook else 'example'} from {r.get('date','?')[:10]} ({r.get('status')})")

    # Rejected-angle warning: only meaningful overlap, not incidental common words.
    topic_sig = _significant(topic_n)
    for r in recent:
        if r.get("status") != "rejected":
            continue
        angle = norm(r.get("angle", ""))
        angle_sig = _significant(angle)
        shared = topic_sig & angle_sig if topic_sig and angle_sig else set()
        containment = bool(len(topic_sig) >= 2 and topic_n and
                           (topic_n in angle or (angle and angle in topic_n)))
        meaningful = bool(shared) and (
            containment or len(shared) >= 3 or
            (len(shared) >= 2 and topic_sig and len(shared) / float(len(topic_sig)) >= 0.5))
        if meaningful:
            reasons.append(f"rejected angle warning ({r.get('date','?')[:10]}): {r.get('angle','')[:100]}")

    # Idea-level duplicate (F2 of the earlier audit): a redraft gets a fresh hook, so the
    # hook comparison alone never catches the same idea twice. Compare the idea itself.
    idea_matches = []
    idea_words = _significant(topic_n)
    if len(idea_words) >= 3:
        for r in recent:
            if r.get("status") not in ("approved", "posted", "remix"):
                continue
            prev = _significant(norm(r.get("topic", "")) + " " + norm(r.get("angle", "")))
            if not prev:
                continue
            overlap = len(idea_words & prev) / float(len(idea_words))
            if overlap >= IDEA_OVERLAP:
                idea_matches.append({"id": r.get("id"), "date": r.get("date"),
                                     "status": r.get("status"), "reason": "idea",
                                     "overlap": round(overlap, 2),
                                     "angle": (r.get("angle") or "")[:100]})
                reasons.append(f"duplicate idea {int(overlap*100)}% from {r.get('date','?')[:10]} "
                               f"({r.get('status')}): {(r.get('angle') or '')[:60]}")
        matches.extend(idea_matches)

    remix = [r for r in rows if r.get("status") == "remix"]
    winners = sorted(remix, key=lambda r: (r.get("metrics") or {}).get("views", 0) if isinstance(r.get("metrics"), dict) else 0, reverse=True)[:5]

    # Corpus check: a thin ledger must never read as a clean bill. Any run-brief idea that
    # overlaps the query blocks, and names its run folder so a human can open it.
    ledger_n = len(rows)
    corpus = corpus_overlap(a.topic, a.hook, exclude_run=a.run)
    for c in corpus:
        reasons.append(f"corpus duplicate {int(c['overlap']*100)}% run {c['run']} ({c['date']}): {c['idea'][:80]}")
        matches.append({"id": c["run"], "date": c["date"], "status": "corpus", "reason": "corpus", "topic": c["idea"]})
    if ledger_n < 10:
        reasons.append(f"ledger thin ({ledger_n} rows): a clean result here is weak evidence; corpus check above is the real one")
    if not corpus_topics():
        reasons.append("corpus empty: no run briefs found, duplicate check is blind")

    blocked = bool(matches)
    out = {"ok": not blocked, "blocked": blocked, "track": a.track, "topic": a.topic,
           "window_days": a.days, "reasons": reasons, "duplicate_matches": matches,
           "ledger_rows": ledger_n, "corpus_hits": len(corpus),
           "remix_winners": [{"date": r.get("date"), "angle": r.get("angle"), "hook": r.get("hook"), "metrics": r.get("metrics")} for r in winners]}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 2 if blocked else 0


def cmd_log(a):
    if a.status not in STATUSES:
        print(f"error: status must be one of {sorted(STATUSES)}", file=sys.stderr)
        return 1
    metrics = {}
    if a.metrics:
        try:
            metrics = json.loads(a.metrics)
        except json.JSONDecodeError:
            print("error: --metrics must be JSON", file=sys.stderr)
            return 1
    ex_hash = h(a.example) if a.example else ""
    row = {
        "id": "h_" + uuid.uuid4().hex[:10],
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "slot": a.slot, "pillar": a.pillar, "topic": a.topic or "",
        "angle": a.angle or "", "hook": a.hook or "",
        "hook_hash": h(a.hook or ""), "example_hash": ex_hash,
        "status": a.status, "reason": a.reason or "", "metrics": metrics,
    }
    p = append_locked(a.track, row)
    print(json.dumps({"ok": True, "logged": row["id"], "date": row["date"], "status": row["status"],
                      "path": p}))
    return 0


def main():
    ap = argparse.ArgumentParser(description="content history check/log")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--track", required=True)
    c.add_argument("--topic", required=True)
    c.add_argument("--hook", required=True)
    c.add_argument("--example", default="")
    c.add_argument("--run", default="")
    c.add_argument("--days", type=int, default=30)
    c.set_defaults(fn=cmd_check)
    lg = sub.add_parser("log")
    lg.add_argument("--track", required=True)
    lg.add_argument("--slot", default="")
    lg.add_argument("--pillar", default="")
    lg.add_argument("--topic", default="")
    lg.add_argument("--angle", default="")
    lg.add_argument("--hook", default="")
    lg.add_argument("--example", default="")
    lg.add_argument("--status", required=True)
    lg.add_argument("--reason", default="")
    lg.add_argument("--metrics", default="")
    lg.set_defaults(fn=cmd_log)
    a = ap.parse_args()
    try:
        return a.fn(a)
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
