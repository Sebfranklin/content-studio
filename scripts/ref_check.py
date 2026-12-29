#!/usr/bin/env python3
"""ref_check.py — prove a reference image was actually used, not just uploaded.

Usage:
  ref_check.py <brief.txt|...> --ref <path>
  ref_check.py --selftest

Why: on the "Why is God so wicked?" film the stickman reference was uploaded into the
Flow project library and never attached to a prompt — no ingredient node in the DOM on
any of the 7 briefs, and the file path appeared in zero briefs. "Present in the project"
was reported as "used". This gate requires BOTH:
  1. the reference path (as given, or its basename) named in the brief text, and
  2. an attachment record: a JSON/text file listing per-batch `shot`, `prepared: true`
     and the reference path, produced by the submitter. Uploaded-but-unattached fails.

Exit 0 proven, 1 missing, 2 selftest failure.
"""
import argparse, json, os, sys


def named_in(brief_paths, ref):
    base = os.path.basename(ref)
    found_in = []
    for p in brief_paths:
        try:
            t = open(p, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        if ref in t or base in t:
            found_in.append(p)
    return found_in


def attachments_ok(record_path, ref):
    """Record: JSON list or object with rows {shot/batch, prepared:true, ref?}."""
    try:
        d = json.load(open(record_path, encoding="utf-8"))
    except Exception:
        try:
            d = [json.loads(l) for l in open(record_path, encoding="utf-8") if l.strip()]
        except Exception:
            return False, "record unreadable"
    rows = d if isinstance(d, list) else d.get("batches") or d.get("rows") or []
    if not rows:
        return False, "record has no rows"
    base = os.path.basename(ref)
    bad = []
    for r in rows:
        if not isinstance(r, dict):
            bad.append("row not an object")
            continue
        if r.get("prepared") is not True and r.get("attached") is not True and r.get("used") is not True:
            bad.append(f"{r.get('shot') or r.get('batch') or '?'}: not marked prepared/attached")
        ref_seen = r.get("ref") or r.get("reference") or ""
        if ref_seen and ref not in str(ref_seen) and base not in str(ref_seen):
            bad.append(f"{r.get('shot') or r.get('batch') or '?'}: different ref {ref_seen!r}")
    return (not bad), ("; ".join(bad) if bad else f"{len(rows)} rows attached")


def selftest():
    import tempfile
    ref = "/data/home/content-studio/assets/personal/stickman-ref.png"
    d = tempfile.mkdtemp(prefix="refcheck-")
    good = os.path.join(d, "good.txt")
    bad = os.path.join(d, "bad.txt")
    open(good, "w").write(f"Use the reference {ref} as the character reference.")
    open(bad, "w").write("Every person is a stickman. No file named.")
    rec_ok = os.path.join(d, "ok.json")
    rec_bad = os.path.join(d, "bad.json")
    json.dump([{"shot": 1, "prepared": True, "ref": ref}], open(rec_ok, "w"))
    json.dump([{"shot": 1, "uploaded": True}], open(rec_bad, "w"))
    a = bool(named_in([good], ref)) and not named_in([bad], ref)
    b = attachments_ok(rec_ok, ref)[0] and not attachments_ok(rec_bad, ref)[0]
    print("selftest:", "PASS" if (a and b) else "FAIL", "| named:", a, "| attachment record:", b)
    return 0 if (a and b) else 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("briefs", nargs="*")
    ap.add_argument("--ref", required=False)
    ap.add_argument("--record", required=False, help="attachment record JSON/JSONL")
    ap.add_argument("--require-named", action="store_true", help="reference path must appear in a brief")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.ref:
        print("ref_check: --ref is required", file=sys.stderr)
        return 1
    problems = []
    if a.briefs:
        hits = named_in(a.briefs, a.ref)
        if not hits:
            problems.append(f"reference never named in any brief ({len(a.briefs)} checked): {os.path.basename(a.ref)}")
        elif a.require_named and len(hits) < len(a.briefs):
            problems.append(f"reference named in {len(hits)}/{len(a.briefs)} briefs")
    else:
        problems.append("no briefs supplied to check")
    if a.record:
        ok, why = attachments_ok(a.record, a.ref)
        if not ok:
            problems.append(f"attachment record unproven: {why}")
    else:
        problems.append("no attachment record: upload alone proves nothing, supply --record")
    if problems:
        print("ref_check: FAIL")
        for p in problems:
            print("  -", p)
        return 1
    print(f"ref_check: PASS — {os.path.basename(a.ref)} named and attached")
    return 0


if __name__ == "__main__":
    sys.exit(main())
