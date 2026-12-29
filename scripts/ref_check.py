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
import argparse, json, os, re, sys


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


# ------------------------------------------------ provenance receipts (task 7)
# e541 is the second film where "present in the project" was recorded as "used", and
# the downloader that refuses to finish without a receipt was bypassed (§D6, §D12).
# These checks read records only: they never open, view or describe an image.
RECEIPT = "flow-receipt.json"
SCENES = "scenes/scenes.json"
MEANING = "meaning-check.json"
APPROVED_MODELS = {"nano-banana-2.1"}


def _ref_required(rdir, brief):
    text = str((brief or {}).get("visual") or "") + " " + str((brief or {}).get("reference") or "")
    return bool(re.search(r"stickman|reference|ref\.png", text, re.I))


def meaning_check_problems(rdir, brief=None):
    brief = brief if isinstance(brief, dict) else _read(os.path.join(rdir, "brief.json"), {})
    p = os.path.join(rdir, MEANING)
    if os.path.isfile(p):
        d = _read(p, {}) or {}
        if str(d.get("verdict", "")).upper() == "PASS" and d.get("reviewer"):
            return []
        return ["meaning check recorded without a reviewer PASS: %s" % (d.get("verdict") or "none")]
    waiver = str((brief or {}).get("meaning_waiver") or "").strip()
    if waiver:
        return []
    return ["ticket 06 has no recorded meaning check and no authorised waiver: an "
            "attachment boolean is not a picture-meaning result"]


def record_meaning_check(rdir, verdict, reviewer, note=""):
    verdict = str(verdict or "").upper()
    if verdict not in ("PASS", "FAIL"):
        return {"ok": False, "error": "verdict must be PASS or FAIL"}
    if not str(reviewer or "").strip():
        return {"ok": False, "error": "a reviewer id is required"}
    import datetime
    d = {"verdict": verdict, "reviewer": reviewer.strip(), "note": str(note)[:300],
         "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
    with open(os.path.join(rdir, MEANING), "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    return {"ok": True, **d}


def run_provenance_problems(rdir, brief=None):
    """Every reason the picture provenance cannot be reproduced from the record."""
    brief = brief if isinstance(brief, dict) else _read(os.path.join(rdir, "brief.json"), {})
    scenes = _read(os.path.join(rdir, SCENES), {}) or {}
    if not scenes:
        return []
    if not _ref_required(rdir, brief):
        return []  # no reference in play: the provenance questions do not arise
    problems = []
    receipt = _read(os.path.join(rdir, RECEIPT), None)
    if not isinstance(receipt, dict) or not receipt:
        problems.append("no Flow receipt (%s): an ad-hoc download cannot prove what was "
                        "generated, with which model, from which reference" % RECEIPT)
        receipt = {}
    else:
        if not (receipt.get("download") or {}).get("ok"):
            problems.append("Flow receipt records no completed download")
        lock = receipt.get("browser_lock") or {}
        if not (lock.get("held") or lock.get("owner")):
            problems.append("Flow receipt records no browser lock: the downloader's own "
                            "lease was bypassed")
        up = receipt.get("reference_upload") or {}
        if not up.get("ok"):
            problems.append("reference image is not recorded as attached (uploaded is not "
                            "attached): no reference_upload.ok receipt")
        elif not str(up.get("path") or "").strip():
            problems.append("reference attachment receipt names no file")
    rows = scenes.get("scenes") or []
    if not rows:
        problems.append("scenes.json holds no scenes")
    for r in rows:
        if not isinstance(r, dict):
            continue
        n = r.get("scene") or r.get("shot") or "?"
        model = str(r.get("model") or receipt.get("model") or "")
        if model not in APPROVED_MODELS:
            problems.append("scene %s model %r is not an approved Flow model (%s)"
                            % (n, model or "unrecorded", ", ".join(sorted(APPROVED_MODELS))))
        url = str(r.get("flow_src") or "")
        if not url:
            problems.append("scene %s records no fetched URL" % n)
        elif "=s0" not in url:
            problems.append("scene %s URL does not carry =s0 (the full-size fetch), so the "
                            "recorded hash cannot be re-derived" % n)
        try:
            width = int(r.get("width") or 0)
        except (TypeError, ValueError):
            width = 0
        if width and width < 768:
            problems.append("scene %s recorded width %d is under 768 px" % (n, width))
        elif not width:
            problems.append("scene %s records no decoded width/height" % n)
        if not re.fullmatch(r"[0-9a-f]{64}", str(r.get("sha256") or "")):
            problems.append("scene %s records no sha256 of the file it landed" % n)
    problems.extend(meaning_check_problems(rdir, brief))
    return problems


def _read(path, default=None):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return default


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
