#!/usr/bin/env python3
"""backup_and_clean.py - push final content assets to Dropbox and clean scratch.

Usage: backup_and_clean.py --run-id ID [--dry-run] [--keep-scratch]
Remote: dropbox:content-pipeline/YYYY-MM-DD/<id>/
Deletes ONLY this repo's tmp/<id>/ (resolved from __file__, so it follows the
repo) after every upload exits 0.
Exit 0 ok, 1 upload/collect error.
"""
import argparse, glob, json, os, shutil, subprocess, sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# ROOT is this repo. Before the 2026-12-28 split the file sat one level
# deeper, so two dirname()s landed on the repo; after the split they landed
# on /data/home and the cleanup looked in a tmp/ that is not this repo's.
WORK_TMP = os.path.join(ROOT, "tmp")
REMOTE_ROOT = "dropbox:content-pipeline"


def run(args, dry):
    cmd = ["rclone"] + args
    if dry:
        cmd.insert(1, "--dry-run")
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    return p.returncode, (p.stderr or p.stdout or "").strip()[-240:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--keep-scratch", action="store_true")
    a = ap.parse_args()
    rid = a.run_id
    rdir = os.path.join(ROOT, "runs", rid)
    tdir = os.path.join(WORK_TMP, rid)
    if not os.path.isdir(rdir):
        print(json.dumps({"ok": False, "error": "run dir missing"})); return 1
    day = datetime.now().strftime("%Y-%m-%d")
    remote = f"{REMOTE_ROOT}/{day}/{rid}"
    jobs, log = [], []
    def add_copy(src, dst, label):
        if os.path.exists(src):
            jobs.append((src, dst, label))
        return None
    # final PNGs
    add_copy(os.path.join(rdir, "renders"), remote + "/renders", "renders")
    # MP4 preview(s)
    for mp4 in glob.glob(os.path.join(WORK_TMP, "%s.*" % rid, "*.mp4")) + glob.glob(os.path.join(tdir, "*.mp4")):
        jobs.append((mp4, remote + "/" + os.path.basename(mp4), "mp4"))
    # shorts pack and JSON artifacts
    add_copy(os.path.join(rdir, "shorts"), remote + "/shorts", "shorts")
    for fn in ("brief.json", "04_draft.json", "render_manifest.json", "03_hooks.json", "02_facts.json", "05_qa.json", "usage.json"):
        p = os.path.join(rdir, fn)
        if os.path.isfile(p):
            jobs.append((p, remote + "/" + fn, fn))
    if not jobs:
        print(json.dumps({"ok": False, "error": "nothing to upload"})); return 1
    failed = False
    for src, dst, label in jobs:
        if os.path.isdir(src):
            # rclone copy dir -> remote dir (creates dst as target)
            rc, err = run(["copy", src, dst, "--create-empty-src-dirs"], a.dry_run)
        else:
            parent = os.path.dirname(dst)
            rc, err = run(["copyto", src, dst], a.dry_run)
        log.append({"item": label, "src": src, "dst": dst, "rc": rc, "error": err if rc else ""})
        if rc != 0:
            failed = True
    cleaned = False
    if not failed and not a.dry_run and not a.keep_scratch:
        # Render now uses tmp/<rid>.<pid> + chrome-profile-<rid>.<pid>; clean all of them.
        _targets = [tdir]
        for _pat in ("chrome-profile-%s.*" % rid, "%s.*" % rid):
            _targets += glob.glob(os.path.join(WORK_TMP, _pat))
        for _t in _targets:
            if os.path.isdir(_t) and os.path.commonpath([os.path.abspath(_t), os.path.abspath(WORK_TMP)]) == os.path.abspath(WORK_TMP):
                shutil.rmtree(_t, ignore_errors=True)
        cleaned = not any(os.path.exists(_t) for _t in _targets)
    print(json.dumps({"ok": not failed, "dry_run": a.dry_run, "remote": remote, "jobs": log, "cleaned": cleaned}, ensure_ascii=False))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
