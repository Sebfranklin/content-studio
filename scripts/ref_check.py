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
# e541 is the second film where "present in the project" was recorded as "used" (§D6),
# and the downloader that proves attachment was bypassed (§D12). These checks bind a
# receipt to THIS run, its project, its reference and the bytes that landed.
RECEIPT = "flow-receipt.json"
SCENES = "scenes/scenes.json"
PROJECT = "flow-project.json"
MEANING = "meaning-check.json"
APPROVED_MODELS = {"nano-banana-2.1"}
PROVENANCE_SOURCES = {"flow-project-zip", "flow-url"}


def _ref_required(rdir, brief):
    text = str((brief or {}).get("visual") or "") + " " + str((brief or {}).get("reference") or "")
    return bool(re.search(r"stickman|reference|ref\.png", text, re.I))


def _probe_size(path):
    """Decoded width/height of the landed file, or (0, 0) when unreadable."""
    import subprocess
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                        "-show_entries", "stream=width,height", "-of", "json", path],
                       capture_output=True, text=True)
    try:
        st = (json.loads(p.stdout or "{}").get("streams") or [{}])[0]
        return int(st.get("width") or 0), int(st.get("height") or 0)
    except Exception:
        return 0, 0


def _sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def scenes_digest(rdir):
    path = os.path.join(rdir, SCENES)
    return _sha256(path) if os.path.isfile(path) else ""


def aggregate_receipt(rdir, model=None, reference=None):
    """Turn the downloader's own artifacts into the receipt the gate reads.

    It does not invent generation metadata. The downloader must record the model and
    the attachment identity; if it does not, this refuses and says so — an honest
    blockage beats a receipt nobody can reproduce. `model` is an assertion, not the
    source: it has to match what the downloader recorded."""
    run_id = os.path.basename(os.path.realpath(rdir))
    doc = _read(os.path.join(rdir, SCENES), None)
    if not isinstance(doc, dict) or not doc:
        return {"ok": False, "error": "no scenes/scenes.json to derive a receipt from"}
    problems = []
    if str(doc.get("source") or "") not in PROVENANCE_SOURCES:
        problems.append("scenes.json source %r is not a downloader output (%s)"
                        % (doc.get("source"), ", ".join(sorted(PROVENANCE_SOURCES))))
    if doc.get("run_id") and str(doc.get("run_id")) != run_id:
        problems.append("scenes.json belongs to run %r, not %r" % (doc.get("run_id"), run_id))
    generation = doc.get("generation") if isinstance(doc.get("generation"), dict) else {}
    recorded_model = str(generation.get("model") or "")
    if not recorded_model:
        problems.append("scenes.json records no generation model: the downloader does not "
                        "emit it, so the model cannot be proven from the record")
    elif model and str(model) != recorded_model:
        problems.append("argued model %r does not match the recorded %r"
                        % (model, recorded_model))
    if not str(generation.get("recorded_by") or "").strip():
        problems.append("scenes.json does not say which producer recorded the generation")
    project = _read(os.path.join(rdir, PROJECT), {}) or {}
    project_url = str(doc.get("project_url") or project.get("project_url") or "")
    if not project_url:
        problems.append("no project URL recorded by the downloader")
    ref = doc.get("reference_upload") if isinstance(doc.get("reference_upload"), dict) else {}
    ref_path = str(ref.get("path") or "")
    ref_sha = str(ref.get("sha256") or "")
    if ref.get("ok") and not (ref_path and re.fullmatch(r"[0-9a-f]{64}", ref_sha)):
        problems.append("reference is marked attached without a path and sha256: uploaded "
                        "is not attached, and an attachment needs an identity")
    rows, missing = [], []
    for r in doc.get("scenes") or []:
        if not isinstance(r, dict):
            continue
        rel = str(r.get("file") or "")
        path = os.path.join(rdir, rel)
        if not rel or not os.path.isfile(path):
            missing.append(rel or "?")
            continue
        w, h = _probe_size(path)
        rows.append({"scene": r.get("scene"), "file": rel, "sha256": _sha256(path),
                     "width": w, "height": h, "flow_src": r.get("flow_src") or ""})
    if missing:
        problems.append("scenes.json names file(s) that are not on disk: " + ", ".join(missing[:4]))
    if not rows:
        problems.append("no landed scene files to bind")
    if problems:
        return {"ok": False, "error": "; ".join(problems[:6]), "problems": problems}
    receipt = {"run_id": run_id, "source": doc.get("source"),
               "model": recorded_model, "generation": generation,
               "project_id": project_url, "project_url": project_url,
               "download": {"ok": True, "zip_bytes": int(doc.get("zip_bytes") or 0),
                            "scenes_json_sha256": scenes_digest(rdir)},
               "reference_upload": {"ok": bool(ref.get("ok")), "path": ref_path,
                                    "sha256": ref_sha},
               "scenes": rows,
               "at": __import__("datetime").datetime.now(
                   __import__("datetime").timezone.utc).isoformat(timespec="seconds")}
    with open(os.path.join(rdir, RECEIPT), "w", encoding="utf-8") as f:
        json.dump(receipt, f, indent=1)
    return {"ok": True, "receipt": RECEIPT, "scenes": len(rows),
            "model": recorded_model}


def meaning_check_problems(rdir, brief=None):
    brief = brief if isinstance(brief, dict) else _read(os.path.join(rdir, "brief.json"), {})
    p = os.path.join(rdir, MEANING)
    # Bind to the CURRENT scene records: editing scenes.json invalidates the review.
    expected_digest = scenes_digest(rdir)
    if os.path.isfile(p):
        d = _read(p, {}) or {}
        if str(d.get("verdict", "")).upper() != "PASS" or not d.get("reviewer"):
            return ["meaning check recorded without a reviewer PASS: %s" % (d.get("verdict") or "none")]
        if d.get("scenes_sha256") and expected_digest and d["scenes_sha256"] != expected_digest:
            return ["meaning check reviewed different scene records (scenes hash mismatch)"]
        if not d.get("scenes_sha256"):
            return ["meaning check is not bound to the scene records it reviewed"]
        return []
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
         "scenes_sha256": _read(os.path.join(rdir, RECEIPT), {}) and
         (_read(os.path.join(rdir, RECEIPT), {}).get("download") or {}).get("scenes_json_sha256")
         or scenes_digest(rdir),
         "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
    with open(os.path.join(rdir, MEANING), "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    return {"ok": True, **d}


def run_provenance_problems(rdir, brief=None):
    """Every reason the picture provenance cannot be reproduced from the record."""
    brief = brief if isinstance(brief, dict) else _read(os.path.join(rdir, "brief.json"), {})
    doc = _read(os.path.join(rdir, SCENES), None)
    if not isinstance(doc, dict) or not doc.get("scenes"):
        return []  # no pictures recorded: nothing to prove
    rows_in = [r for r in doc.get("scenes") or [] if isinstance(r, dict)]
    wants_ref = _ref_required(rdir, brief)
    is_flow = (str(doc.get("source") or "") in PROVENANCE_SOURCES
               or any(r.get("flow_src") or r.get("flow_filename") or r.get("model")
                      for r in rows_in))
    if not is_flow and not wants_ref:
        return []  # a locally-made picture set with no reference claim has no Flow receipt
    run_id = os.path.basename(os.path.realpath(rdir))
    problems = []
    receipt = _read(os.path.join(rdir, RECEIPT), None)
    if not isinstance(receipt, dict) or not receipt:
        problems.append("no Flow receipt (%s): an ad-hoc download cannot prove what was "
                        "generated, with which model, from which reference" % RECEIPT)
        receipt = {}
    else:
        if receipt.get("run_id") != run_id:
            problems.append("receipt belongs to run %r, not %r"
                            % (receipt.get("run_id"), run_id))
        if not (receipt.get("download") or {}).get("ok"):
            problems.append("Flow receipt records no completed download")
        if str((receipt.get("download") or {}).get("scenes_json_sha256") or "") != scenes_digest(rdir):
            problems.append("receipt is not bound to the current scenes.json (digest mismatch)")
        generation = receipt.get("generation") if isinstance(
            receipt.get("generation"), dict) else {}
        if not str(generation.get("model") or ""):
            problems.append("receipt records no generation model: provenance cannot be "
                            "proven from the downloader's own record")
        if not str(generation.get("recorded_by") or "").strip():
            problems.append("receipt does not say which producer recorded the generation")
        up = receipt.get("reference_upload") or {}
        if wants_ref:
            if not up.get("ok"):
                problems.append("reference image is not recorded as attached")
            if not (up.get("path") and re.fullmatch(r"[0-9a-f]{64}", str(up.get("sha256") or ""))):
                problems.append("reference attachment records no path/sha256 identity")
            elif os.path.isfile(str(up["path"])) and _sha256(up["path"]) != up["sha256"]:
                problems.append("reference attachment hash does not match the reference file")
            elif not os.path.isfile(str(up["path"])):
                problems.append("reference attachment path does not exist: " + str(up["path"]))
    if str(receipt.get("model") or "") not in APPROVED_MODELS:
        problems.append("model %r is not an approved Flow model (%s)"
                        % (receipt.get("model") or "unrecorded", ", ".join(sorted(APPROVED_MODELS))))
    landed = {str(r.get("file")): r for r in receipt.get("scenes") or [] if isinstance(r, dict)}
    for r in rows_in:
        n, rel = r.get("scene") or r.get("shot") or "?", str(r.get("file") or "")
        path = os.path.join(rdir, rel)
        row = landed.get(rel)
        if row is None:
            problems.append("scene %s has no receipt row for %s" % (n, rel or "?"))
        if not rel or not os.path.isfile(path):
            problems.append("scene %s file is missing on disk (%s)" % (n, rel or "?"))
            continue
        if row:
            if row.get("sha256") != _sha256(path):
                problems.append("scene %s landed bytes do not match the receipt hash" % n)
            if int(row.get("width") or 0) < 768:
                problems.append("scene %s recorded width %s is under 768 px"
                                % (n, row.get("width") or 0))
            if not row.get("height"):
                problems.append("scene %s recorded no height" % n)
        src = str(r.get("flow_src") or (row or {}).get("flow_src") or "")
        if src and "=s0" not in src:
            problems.append("scene %s URL is not the full-size =s0 fetch" % n)
    if str(receipt.get("source") or "") == "flow-url" and \
            not any("=s0" in str(r.get("flow_src") or "") for r in rows_in):
        problems.append("flow-url receipt records no full-size =s0 URL for any scene")
    if any(isinstance(r, dict) and r.get("flow_src") for r in rows_in):
        pass  # per-scene =s0 already checked above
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
