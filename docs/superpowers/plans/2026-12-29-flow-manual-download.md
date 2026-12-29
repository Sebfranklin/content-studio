# Flow Manual Download Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Remove the standalone Flow ZIP downloader while making the skill-directed Flow UI route produce receipts that still pass the render gate.

**Architecture:** Move only pure DOM-evidence parsing, scene mapping, and receipt construction into `flow_evidence.mjs`; it must not control a browser or fetch/download/extract files. The Google Flow skill directs UI operations and ZIP download, then records the browser, generation, reference, scene, and byte evidence consumed by the unchanged fail-closed parts of content-studio's provenance gate.

**Tech Stack:** JavaScript ES modules, Python standard library, Playwright/CDP snippets documented in Markdown, existing content-studio tests.

**Spec:** `docs/superpowers/specs/2026-12-29-flow-manual-download.md`

## Global Constraints

- The agent operates and downloads only through the Google Flow skill's instructions and Flow UI.
- Keep the current browser lease, project identity, model, reference attachment, and byte-provenance checks fail-closed.
- Do not change image model, scene count, content format, or publishing behavior.
- The evidence module may validate/build artifacts but may not connect to CDP, click Flow controls, download, or extract the ZIP.

## Review Focus

- A UI download with no `Browser.downloadWillBegin`/completion evidence must be rejected.
- Gallery order or a content-derived ZIP filename must never be treated as scene order.
- An uploaded-but-unattached reference must still be rejected.
- A hand-authored or mismatched transaction must still be rejected.
- A missing helper must not make any test silently skip the Flow evidence checks.

---

### Task 1: Pin the manual-only contract with a failing test

**Files:**
- Modify: `tests/test_studio_pipeline.py`
- Test: `tests/test_studio_pipeline.py::test_flow_evidence_module_is_not_a_downloader_and_skill_owns_manual_download`

**Interfaces:**
- The test reads versioned and installed `SKILL.md` and `flow_evidence.mjs` files.
- It requires the skill to describe lock → Flow project UI download → exact scene mapping, and rejects any reference to `flow_download_zip.mjs`.
- It requires evidence-module copies to match and forbids browser/CDP/download/extraction APIs in that module.

- [ ] **Step 1: Write the test and run it**; it must fail because the skill still references the downloader and the evidence module does not exist.
- [ ] **Step 2: Keep the failure assertion-specific**, not an import or syntax error.

### Task 2: Separate evidence logic from browser downloading

**Files:**
- Create: `/data/home/skills-repo/skills/google-flow/scripts/flow_evidence.mjs`
- Create: `/data/home/.agents/skills/google-flow/flow_evidence.mjs`
- Delete: `/data/home/skills-repo/skills/google-flow/scripts/flow_download_zip.mjs`
- Delete: `/data/home/.agents/skills/google-flow/flow_download_zip.mjs`
- Modify: `tests/test_studio_pipeline.py`

**Interfaces:**
- Preserve pure exports used by the receipt tests: `sha256Hex`, `imageDimensions`, `fullSizeUrl`, `COMPLETION_SELECTOR`, `captureCompletionDOM`, `messagesFromCapture`, `createSelectorVerification`, `verifyCompletionCapture`, `parseSceneList`, `parseModelEvidence`, `buildScenesDoc`, `sceneFromText`, `mapScenes`, and the evidence self-test.
- Set the transaction producer to `flow_evidence.mjs@1`; the evidence module must contain no browser/session launch, CDP command, ZIP download/extraction, or network-fetch call.

- [ ] **Step 1: Add the pure-module self-test before deleting the old file.**
- [ ] **Step 2: Run the focused Flow-evidence tests and watch the old contract fail.**
- [ ] **Step 3: Extract only pure evidence/mapping code; omit the download CLI and its browser/network operations.**
- [ ] **Step 4: Update all content-studio test imports and transaction fixtures to the new marker.**
- [ ] **Step 5: Run the evidence module self-test and focused receipt tests.**

### Task 3: Make the skill UI route satisfy the receipt contract

**Files:**
- Modify: `/data/home/skills-repo/skills/google-flow/SKILL.md`
- Modify: `/data/home/.agents/skills/google-flow/SKILL.md`
- Modify: `scripts/flow_receipt.py`
- Modify: `scripts/ref_check.py`
- Modify: `tests/test_studio_pipeline.py`

**Interfaces:**
- The skill documents lock ownership, the global **More options → Download project** UI path, download-start/completion capture, ZIP hash and retention, prompt-based mapping, per-scene full-size source-byte verification, and the existing reference-attachment receipt.
- Receipt and validator diagnostics name `flow_evidence.mjs@1`, not the removed downloader.
- No path may infer model or reference use from prompt prose or project-library presence alone.

- [ ] **Step 1: Add failing assertions for manual download evidence and the new receipt producer marker.**
- [ ] **Step 2: Run those assertions against the current skill/validators and confirm they fail for the expected missing UI evidence and old producer marker.**
- [ ] **Step 3: Update both skill copies and the receipt contract without relaxing existing validation.**
- [ ] **Step 4: Run reference/provenance tests and the manual-only skill test.**

### Task 4: Verify and deliver both repository changes

**Files:**
- Review both repository diffs; do not include unrelated working-tree edits.

- [ ] **Step 1: Search both repositories and installed skill paths for `flow_download_zip`; expect no live references or files.**
- [ ] **Step 2: Run `node .../flow_evidence.mjs --selftest`, `python3 scripts/ref_check.py --selftest`, the focused Flow tests, and the complete content-studio test suite.**
- [ ] **Step 3: Run the skill repository's validation and inspect the final skill source/installed copies.**
- [ ] **Step 4: Obtain the required review receipt, commit each repository separately, and open separate PRs; keep unrelated content-studio edits untouched.**
