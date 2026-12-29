#!/usr/bin/env python3
"""flow_receipt.py - derive the Flow provenance receipt the render gate reads.

Usage:
  flow_receipt.py --run-id RUN_ID --model nano-banana-2.1 [--reference assets/personal/stickman-ref.png]

Why: flow_download_zip.mjs writes scenes/scenes.json and flow-project.json, which carry
the project and the file names but no dimensions, hashes or generation record. The render
gate needs a receipt bound to THIS run, its project, its reference and the bytes that
landed, so this reads the downloader's own artifacts and the files on disk and writes
flow-receipt.json.

It invents nothing. The model is an ASSERTION compared against what the downloader
recorded in scenes.json.generation; if the downloader records no model, this refuses and
that refusal is the honest blocker (the installed downloader does not emit one yet).

Exit codes: 0 receipt written, 2 refused (nothing written), 3 bad arguments.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ref_check  # noqa: E402
import run_layout  # noqa: E402


def main(argv):
    ap = argparse.ArgumentParser(description="write flow-receipt.json from the downloader artifacts")
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--model", default="",
                    help="assert the model used; must match scenes.json.generation.model "
                         "(approved: " + ", ".join(sorted(ref_check.APPROVED_MODELS)) + ")")
    ap.add_argument("--reference", default="", help="reference image actually attached")
    a = ap.parse_args(argv)
    rdir = os.path.join(run_layout.RUNS, a.run_id)
    if not os.path.isdir(rdir):
        print(json.dumps({"ok": False, "error": "run not found: " + a.run_id}))
        return 3
    res = ref_check.aggregate_receipt(rdir, a.model, a.reference or None)
    print(json.dumps(res, indent=1))
    return 0 if res.get("ok") else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
