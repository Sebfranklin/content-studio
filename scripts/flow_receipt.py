#!/usr/bin/env python3
"""flow_receipt.py - derive the Flow provenance receipt the render gate reads.

Usage:
  flow_receipt.py --run-id RUN_ID --model nano-banana-2.1 [--reference assets/personal/stickman-ref.png]

The Google Flow skill records the project, generation, reference, download and landed
scene evidence from the Flow UI route. This script checks those records against the files
on disk and writes flow-receipt.json; it does not operate the browser or download images.

It invents nothing. The model is an ASSERTION compared against the captured generation
record; if that evidence does not name the model, this refuses and leaves the run blocked.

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
    ap = argparse.ArgumentParser(description="write flow-receipt.json from captured Flow evidence")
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
