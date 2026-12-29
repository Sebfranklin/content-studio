#!/usr/bin/env python3
"""run_layout.py - one canonical run layout, resumable runs, honest ticket evidence.

Usage:
  import run_layout as rl
  rl.normalize(rdir)                  # non-destructive import of a legacy layout
  rl.in_progress("personal")          # runs of a track that are not finished
  rl.set_ticket(rdir, "01-research.md", "DONE", ["02_facts.json 14 sources"])
  rl.mark_stage(rdir, "research", True, ["02_facts.json 14 sources"])

Why: two finished runs used two different layouts (39e4: shots-pre.json + audio/*,
0217: shorts/shots.json + shorts/tts_fast.mp3), so every later step had to know
both. Here is the one layout, the import that keeps the old files untouched, and
the resume lookup that stops a second run being created for the same work.

Canonical layout (the only paths a renderer may read):
  runs/<run_id>/08_caption.md
  runs/<run_id>/09_plan.md
  runs/<run_id>/shots.json            [{shot|scene, start, end, line|spoken, ...}]
  runs/<run_id>/audio/vo-final.mp3
  runs/<run_id>/audio/stt-words.json  {"timing":"seconds","words":[{text,start,end}]}
  runs/<run_id>/scenes/scenes.json    {"count":N,"scenes":[{scene,file,...}]}
  runs/<run_id>/out/

Exit codes used by the CLI: 0 ok, 2 conflict/blocked, 3 bad arguments.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RUNS = os.path.join(ROOT, "runs")

CAPTION = "08_caption.md"
PLAN = "09_plan.md"
SHOTS = "shots.json"
VOICE = "audio/vo-final.mp3"
WORDS = "audio/stt-words.json"
SCENES = "scenes/scenes.json"
OUTDIR = "out"

# Every place a legacy run put each artefact. Order is preference, not truth:
# a second copy that differs is a conflict, never a silent pick.
_LEGACY = {
    "shots": ["shots-pre.json", "shorts/shots.json", "shotlist.json"],
    "words": ["audio/stt-words.json", "shorts/tts_words_fast.json",
              "shorts/stt_words.json", "audio/words.json"],
    "voice": ["audio/vo-final.mp3", "shorts/tts_fast.mp3", "audio/vo-raw.mp3",
              "shorts/tts_emotional.mp3"],
}

# Stage name -> the ticket file that owns it. A stage validates or it does not.
TICKETS = [
    "00-prior-lessons.md", "01-research.md", "02-packaging.md", "03-hooks.md",
    "04-script-story.md", "05-engagement.md", "06-image-prompts.md",
    "07-voiceover.md", "08-captions-sync.md", "09-video-build.md",
    "10-sound-design.md", "11-qa-delivery.md", "12-critic-review.md",
]
STAGE_TICKET = {
    "prior_lessons": "00-prior-lessons.md",
    "research": "01-research.md",
    "packaging": "02-packaging.md",
    "hooks": "03-hooks.md",
    "draft": "04-script-story.md",
    "engagement": "05-engagement.md",
    "image_prompts": "06-image-prompts.md",
    "voiceover": "07-voiceover.md",
    "captions": "08-captions-sync.md",
    "render": "09-video-build.md",
    "sound": "10-sound-design.md",
    "delivery": "11-qa-delivery.md",
    "critic": "12-critic-review.md",
}
TERMINAL_STAGES = {"posted", "dropped", "delivered", "complete", "archived"}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _real(path: str) -> str:
    """Resolve the path first: runs/ is a symlink and os.replace would swap the link."""
    return os.path.realpath(path)


def _sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class _FileLock:
    """One writer per file, held across processes."""

    def __init__(self, path: str):
        self.path = _real(path) + ".lock"
        self.fh = None

    def __enter__(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.fh = open(self.path, "a+", encoding="utf-8")
        fcntl.flock(self.fh.fileno(), fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        try:
            fcntl.flock(self.fh.fileno(), fcntl.LOCK_UN)
        finally:
            self.fh.close()


def atomic_write_json(path: str, data) -> None:
    target = _real(path)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    tmp = target + ".tmp.%d" % os.getpid()
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, target)


def atomic_write_text(path: str, text: str) -> None:
    target = _real(path)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    tmp = target + ".tmp.%d" % os.getpid()
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, target)


def read_json(path: str, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


# ---------------------------------------------------------------- words schema

def canonical_words(raw, hint_duration=None):
    """AssemblyAI transcripts (milliseconds) and TTS word lists (seconds) -> one shape.

    The unit guess is the risky part: 0..300 is 0.3 s in one file and 300 ms in
    another. Pass hint_duration (the voice clip length) and the closer reading
    wins; without it, a list whose last word ends past 60 is read as milliseconds,
    and the conversion is recorded either way.
    """
    if isinstance(raw, dict) and isinstance(raw.get("words"), list):
        words, timing = raw["words"], raw.get("timing")
    elif isinstance(raw, list):
        words, timing = raw, None
    else:
        raise ValueError("stt words: expected a list or an object with a words list")
    rows = []
    for w in words:
        if not isinstance(w, dict):
            continue
        text = str(w.get("text") or w.get("word") or "").strip()
        if not text:
            continue
        try:
            start = float(w.get("start"))
            end = float(w.get("end"))
        except (TypeError, ValueError):
            continue
        rows.append({"text": text, "start": start, "end": end})
    if not rows:
        raise ValueError("stt words: no timed words found")
    last = max(r["end"] for r in rows)
    convert = False
    if timing not in ("milliseconds", "seconds"):
        if hint_duration and last > 0:
            as_seconds = abs(last - hint_duration)
            as_millis = abs(last / 1000.0 - hint_duration)
            convert = as_millis < as_seconds
        elif last > 60:
            convert = True
    if convert:
        for r in rows:
            r["start"] = round(r["start"] / 1000.0, 3)
            r["end"] = round(r["end"] / 1000.0, 3)
        timing = "milliseconds"
    return {
        "timing": "seconds",
        "converted_from": timing or "seconds",
        "count": len(rows),
        "words": rows,
    }


# ------------------------------------------------------------------- normalize

def _candidates(rdir: str, kind: str):
    out = []
    for rel in _LEGACY[kind]:
        p = os.path.join(rdir, rel)
        if os.path.isfile(p):
            out.append(rel)
    return out


def _atomic_copy(src: str, dest: str) -> None:
    """Land a legacy file at its canonical path in one rename, never half-written."""
    tmp = dest + ".partial"
    shutil.copy2(src, tmp)
    os.replace(tmp, dest)


def normalize(rdir: str, copy_legacy: bool = True) -> dict:
    """Copy legacy artefacts into the canonical paths. Never deletes a legacy file.

    Two phases: every candidate is read and every conflict found BEFORE a single
    file is written, then the copies land atomically. A conflicting voice take
    used to be discovered after shots.json had already been copied, which left a
    half-migrated run that looked canonical.

    Returns {ok, actions[], conflicts[], layout, missing[]}. A conflicting copy
    (two different files that would land on the same canonical path) is rejected
    whole: nothing is written and the caller sees both paths.
    """
    rdir = os.path.realpath(rdir)
    if not os.path.isdir(rdir):
        return {"ok": False, "error": "run dir not found", "conflicts": []}
    conflicts = []

    # ---------------------------------------------------------------- plan
    # 1. shots.json: copy the one legacy file; two different ones is a conflict.
    canon_shots = os.path.join(rdir, SHOTS)
    shots_src = None
    if not os.path.isfile(canon_shots):
        cands = _candidates(rdir, "shots")
        if len(cands) > 1:
            hashes = {c: _sha(os.path.join(rdir, c)) for c in cands}
            if len(set(hashes.values())) > 1:
                conflicts.append({"target": SHOTS, "copies": cands,
                                  "why": "two different shot lists; pick one by hand"})
            else:
                cands = cands[:1]
        if len(cands) == 1:
            shots_src = cands[0]

    # 2. audio/vo-final.mp3
    canon_voice = os.path.join(rdir, VOICE)
    voice_src = None
    if not os.path.isfile(canon_voice):
        cands = _candidates(rdir, "voice")
        if len(cands) > 1:
            hashes = {c: _sha(os.path.join(rdir, c)) for c in cands}
            if len(set(hashes.values())) > 1:
                conflicts.append({"target": VOICE, "copies": cands,
                                  "why": "two different voice takes; keep the delivered one"})
                cands = []
        if len(cands) == 1:
            voice_src = cands[0]

    # 3. audio/stt-words.json: detect conflicting transcripts and validate before any write.
    canon_words = os.path.join(rdir, WORDS)
    w_cands = _candidates(rdir, "words")
    if len(w_cands) > 1:
        digests = {sha256_file(os.path.join(rdir, c)) for c in w_cands}
        if len(digests) > 1:
            conflicts.append({"target": WORDS, "copies": w_cands,
                              "why": "two different transcripts; keep the delivered one"})
            w_cands = []
    source = w_cands[0] if w_cands else None
    canon = None
    if source:
        try:
            canon = canonical_words(read_json(os.path.join(rdir, source), None))
        except Exception as e:
            conflicts.append({"target": WORDS, "copies": [source], "why": str(e)})

    # Nothing has been written yet: a conflict leaves the run exactly as it was.
    if conflicts:
        return {"ok": False, "conflicts": conflicts, "actions": [],
                "missing": [], "layout": "blocked"}

    # --------------------------------------------------------------- write
    actions, missing = [], []
    os.makedirs(os.path.join(rdir, "audio"), exist_ok=True)
    os.makedirs(os.path.join(rdir, "scenes"), exist_ok=True)

    if shots_src:
        _atomic_copy(os.path.join(rdir, shots_src), canon_shots)
        actions.append({"from": shots_src, "to": SHOTS, "what": "shots"})
    if not os.path.isfile(canon_shots):
        missing.append(SHOTS)

    if voice_src:
        _atomic_copy(os.path.join(rdir, voice_src), canon_voice)
        actions.append({"from": voice_src, "to": VOICE, "what": "voice"})
    if not os.path.isfile(canon_voice):
        missing.append(VOICE)

    # A legacy file already at the canonical path is kept beside it under legacy/
    # before it is rewritten.
    if source:
        current = read_json(canon_words, None)
        if current != canon:
            if os.path.isfile(canon_words) and current is not None:
                legacy_dir = os.path.join(rdir, "legacy")
                os.makedirs(legacy_dir, exist_ok=True)
                bak = os.path.join(legacy_dir, os.path.basename(source) + ".raw.json")
                if not os.path.isfile(bak):
                    shutil.copy2(canon_words, bak)
                    actions.append({"from": WORDS, "to": os.path.relpath(bak, rdir),
                                    "what": "stt backup"})
            atomic_write_json(canon_words, canon)
            actions.append({"from": source, "to": WORDS, "what": "stt normalised",
                            "timing": canon["converted_from"]})
    if not os.path.isfile(canon_words):
        missing.append(WORDS)

    # 4. scenes/scenes.json is created by the download step, not here.
    if not os.path.isfile(os.path.join(rdir, SCENES)):
        missing.append(SCENES)
    os.makedirs(os.path.join(rdir, OUTDIR), exist_ok=True)

    return {"ok": True, "actions": actions, "conflicts": [],
            "missing": missing, "layout": "canonical" if not missing else "partial",
            "run_dir": rdir, "at": now_iso()}


# --------------------------------------------------------------------- tickets

def ticket_path(rdir: str, name: str) -> str:
    return os.path.join(rdir, "tickets", name)


def parse_ticket(text: str) -> dict:
    """Read one ticket the way the gates read it: status, ticked criteria, evidence,
    verdict and reviewer id. A status line alone is not a completed ticket."""
    text = str(text or "")
    status = re.search(r"(?m)^Status:\s*(\w+)", text)
    criteria = [{"checked": bool(m.group(1).strip()), "text": m.group(2).strip()}
                for m in re.finditer(r"(?m)^- \[([ xX])\]\s*(.*)$", text)]
    verdict_line = re.search(r"(?m)^- Critic verdict:\s*(.*)$", text)
    reviewer_line = re.search(r"(?m)^- Reviewer:\s*(\S+)", text)
    verdict = verdict_line.group(1).strip() if verdict_line else ""
    m = re.search(r"reviewer:\s*([^)\s]+)", verdict)
    reviewer = m.group(1) if m else (reviewer_line.group(1) if reviewer_line else "")
    block = re.search(r"(?s)## Evidence\s*(.*)$", text)
    evidence = [ln[2:].strip() for ln in (block.group(1).splitlines() if block else [])
                if ln.startswith("- ")]
    return {"status": status.group(1).upper() if status else "MISSING",
            "criteria": criteria, "evidence": evidence,
            "verdict": verdict, "reviewer": reviewer,
            "passed": verdict.upper().startswith("PASS") and bool(reviewer)}


def _evidence_is_linked(rdir: str, line: str) -> bool:
    """An evidence line is a link when it names a real file of THIS run, or a
    live-looking URL. Relative paths resolve only from the run; an unrelated cwd
    can never supply evidence."""
    if re.search(r"https://\S+\.\S+", str(line)):
        return True
    if re.search(r"\b[0-9a-f]{64}\b", str(line)):
        return True   # a content hash names the bytes the evidence is about
    for raw in re.split(r"[\s,;()\[\]]+", str(line)):
        tok = raw.strip("`'\".")
        if not tok or tok in ("/", "./", "../", "~") or ("." not in tok and "/" not in tok):
            continue
        for cand in (tok, tok.rstrip("/")):
            if not cand or cand.startswith("-"):
                continue
            if os.path.isabs(cand):
                if os.path.exists(cand):
                    return True
            elif os.path.exists(os.path.join(rdir, cand)):
                return True
    return False


def ticket_problems(rdir: str, names=None, require_done: bool = True,
                    new_evidence=None) -> list:
    """Every reason these tickets are not finished work, in the order they block.

    `require_done=False` is the view a producer needs when it is about to write the
    DONE itself: the criteria, evidence and reviewer verdict must already be there."""
    problems = []
    for name in (names if names is not None else TICKETS):
        p = ticket_path(rdir, name)
        if not os.path.isfile(p):
            problems.append("ticket %s is missing" % name)
            continue
        t = parse_ticket(open(p, encoding="utf-8").read())
        if require_done and t["status"] != "DONE":
            problems.append("ticket %s is %s, not DONE" % (name, t["status"]))
        open_boxes = [c for c in t["criteria"] if not c["checked"]]
        if open_boxes:
            problems.append("ticket %s has %d unchecked criterion/criteria (first: %r)"
                            % (name, len(open_boxes), open_boxes[0]["text"][:70]))
        if not t["passed"]:
            problems.append("ticket %s has no reviewer PASS verdict (found %r)"
                            % (name, t["verdict"][:60] or "nothing"))
        evidence = list(new_evidence or []) + list(t["evidence"])
        if not evidence:
            problems.append("ticket %s carries no evidence lines" % name)
        elif not any(_evidence_is_linked(rdir, str(e)) for e in evidence):
            problems.append("ticket %s evidence names no file, command or URL" % name)
    return problems


def stage_problems(rdir: str, stage: str) -> list:
    """The tickets one stage owns, checked the same way render and delivery check them."""
    name = STAGE_TICKET.get(stage)
    if not name:
        return ["no ticket for stage " + str(stage)]
    return ticket_problems(rdir, [name])


def _ticket_gate_problems(rdir: str, name: str, text: str, new_evidence=None) -> list:
    """A single ticket's own gate, without the status test (the transition writes it).

    Evidence supplied BY the transition counts: a producer's receipt is written as part
    of closing the ticket, and checking only the previous lines would refuse it."""
    t = parse_ticket(text)
    evidence = list(new_evidence or []) + list(t["evidence"])
    problems = []
    open_boxes = [c for c in t["criteria"] if not c["checked"]]
    if open_boxes:
        problems.append("%d unchecked criterion/criteria (first: %r)"
                        % (len(open_boxes), open_boxes[0]["text"][:60]))
    if not t["passed"]:
        problems.append("no reviewer PASS verdict (found %r)" % (t["verdict"][:50] or "nothing"))
    if not evidence:
        problems.append("no evidence lines")
    elif not any(_evidence_is_linked(rdir, str(e)) for e in evidence):
        problems.append("evidence names no file, command or URL")
    return problems


def record_review(rdir: str, name: str, verdict: str, reviewer: str, note: str = "") -> dict:
    """Write the reviewer's own PASS/FAIL. The status is left alone: a reviewer
    records a judgement, it does not close the ticket."""
    if name not in TICKETS:
        return {"ok": False, "error": "unknown ticket " + str(name)}
    path = ticket_path(rdir, name)
    if not os.path.isfile(path):
        return {"ok": False, "error": "ticket not found: " + name}
    verdict = str(verdict).upper()
    if verdict not in ("PASS", "FAIL"):
        return {"ok": False, "error": "verdict must be PASS or FAIL"}
    if not str(reviewer or "").strip():
        return {"ok": False, "error": "a reviewer id is required: an anonymous PASS is not one"}
    line = "- Critic verdict: %s (reviewer: %s)" % (verdict, reviewer.strip())
    with _FileLock(path):
        text = open(path, encoding="utf-8").read()
        old_verdict = re.search(r"(?m)^- Critic verdict:\s*(.*)$", text)
        if old_verdict:
            new = re.sub(r"(?m)^- Critic verdict:.*$", lambda _m: line, text, count=1)
            # Keep the superseded judgement: the last verdict wins, the history stays.
            new = new.rstrip() + "\n- Verdict history: %s · %s · %s\n" % (
                now_iso(), old_verdict.group(1)[:120], reviewer.strip())
        else:
            new = re.sub(r"(?m)^## Evidence\s*$",
                         "## Critic verification\n%s\n\n## Evidence" % line, text, count=1)
            if new == text:
                new = text.rstrip() + "\n\n## Critic verification\n%s\n" % line
        if not re.search(r"(?m)^- Reviewer:\s*\S+", new):
            new = new.replace(line, line + "\n- Reviewer: " + reviewer.strip(), 1)
        if note:
            new = new.rstrip() + "\n- Review note: " + str(note)[:200] + "\n"
        atomic_write_text(path, new)
    return {"ok": True, "ticket": name, "verdict": verdict, "reviewer": reviewer}


def set_ticket(rdir: str, name: str, status: str, evidence=None, note: str = "") -> dict:
    """Rewrite one ticket's status and evidence atomically. Failures never land here.

    A DONE without a reviewer PASS is refused: that is exactly how e541 shipped five
    DONE tickets reading 'PENDING REVIEW' (§D2)."""
    if name not in TICKETS:
        return {"ok": False, "error": "unknown ticket " + str(name)}
    path = ticket_path(rdir, name)
    if not os.path.isfile(path):
        return {"ok": False, "error": "ticket not found: " + name}
    status = str(status).upper()
    if status not in ("OPEN", "DONE", "BLOCKED"):
        return {"ok": False, "error": "status must be OPEN, DONE or BLOCKED"}
    evidence = [str(x) for x in (evidence or []) if str(x).strip()]
    with _FileLock(path):
        with open(path, encoding="utf-8") as f:
            text = f.read()
        m = re.search(r"(?m)^- Critic verdict:\s*(.*)$", text)
        verdict = (m.group(1).strip() if m else "OPEN") or "OPEN"
        if status == "DONE":
            # The manual path is held to the same gate as mark_stage: a typed PASS is
            # not a finished ticket (§D1).
            unmet = _ticket_gate_problems(rdir, name, text, evidence)
            if unmet:
                return {"ok": False, "error": "refusing DONE for %s: %s"
                                              % (name, "; ".join(unmet[:3])),
                        "problems": unmet}
        new = re.sub(r"(?m)^Status:.*$", "Status: " + status, text, count=1)
        if "Status:" not in new:
            new = "Status: " + status + "\n\n" + new
        if status != "DONE" and verdict.upper() in ("OPEN", ""):
            verdict = "PENDING REVIEW"
        stamp = f"{now_iso()} · {status}" + (f" · {note}" if note else "")
        block = "\n".join([stamp] + ["- " + e for e in evidence]
                          + ["- Critic verdict: " + verdict]) + "\n"
        history = re.findall(r"(?m)^- (?:(?:Review|Verdict) history|Review note):.*$", new)
        head = re.search(r"(?m)^## Evidence\s*$", new)
        if head:
            new = new[:head.end()] + "\n" + block
        else:
            new = new.rstrip() + "\n\n## Evidence\n" + block
        if history:
            new = new.rstrip() + "\n" + "\n".join(history) + "\n"
        atomic_write_text(path, new)
    return {"ok": True, "ticket": name, "status": status, "evidence": evidence}


# ------------------------------------------------------------- one stage marker
STAGE_FILE = "stage.json"
STAGE_OF_TICKET = {t: st for st, t in STAGE_TICKET.items()}
TRANSITION_LOCK = ".transition"


def set_stage(rdir: str, stage: str, status: str = "started", evidence=None, extra=None) -> dict:
    """One writer for stage.json, under the same lock as the tickets.

    A stage marker is a claim about progress, so it is written after the ticket
    transition, never before (§D11)."""
    path = os.path.join(rdir, STAGE_FILE)
    with _FileLock(path):
        cur = read_json(path, {}) or {}
        cur.update({"stage": stage, "status": status,
                    "evidence": [str(e) for e in (evidence or [])],
                    "updated_at": now_iso()})
        cur.update(extra or {})
        atomic_write_json(path, cur)
        return cur


def _transition(rdir: str, fn):
    """One run-level lock for ticket+marker writes, so the pair cannot interleave."""
    with _FileLock(os.path.join(rdir, "tickets", TRANSITION_LOCK)):
        return fn()


def transition_ticket(rdir: str, name: str, status: str, evidence=None, note: str = "") -> dict:
    """The manual/producer path: same gate as mark_stage, and the marker follows.

    The marker is written 'pending' before the ticket and final after it, so a crash
    midway leaves an honest in-between state instead of a stale success."""
    stage = STAGE_OF_TICKET.get(name)

    def run():
        if stage:
            set_stage(rdir, stage, "pending", [])
        res = set_ticket(rdir, name, status, evidence, note)
        if res.get("ok") and stage:
            set_stage(rdir, stage, "done" if status == "DONE" else
                      ("blocked" if status == "BLOCKED" else "open"), evidence or [])
        return res
    return _transition(rdir, run)


def mark_stage(rdir: str, stage: str, ok: bool, evidence=None, note: str = "") -> dict:
    """A validated stage marks its ticket DONE; a failure marks it BLOCKED.

    DONE is only allowed when the ticket itself is finished work: checked criteria,
    linked evidence and a reviewer PASS. Anything less records BLOCKED with the
    reasons, and the stage marker follows the ticket, under one lock."""
    name = STAGE_TICKET.get(stage)
    if not name:
        return {"ok": False, "error": "no ticket for stage " + str(stage)}
    evidence = [str(x) for x in (evidence or []) if str(x).strip()]

    def run():
        if not ok:
            set_stage(rdir, stage, "pending", [])
            res = set_ticket(rdir, name, "BLOCKED", evidence, note or "stage failed")
            if res.get("ok"):
                set_stage(rdir, stage, "blocked", evidence)
            return {**res, "status": "BLOCKED"}
        problems = ticket_problems(rdir, [name], require_done=False, new_evidence=evidence)
        if problems:
            set_stage(rdir, stage, "pending", [])
            res = set_ticket(rdir, name, "BLOCKED", problems + evidence,
                             note="prerequisites unmet")
            set_stage(rdir, stage, "blocked", problems if res.get("ok") else evidence)
            return {"ok": False, "status": "BLOCKED", "ticket": name,
                    "error": "ticket prerequisites unmet", "problems": problems}
        set_stage(rdir, stage, "pending", [])
        res = set_ticket(rdir, name, "DONE", evidence, note)
        if not res.get("ok"):
            set_stage(rdir, stage, "blocked", [res.get("error", "")])
            return {**res, "status": "BLOCKED"}
        set_stage(rdir, stage, "done", evidence)
        return {**res, "status": "DONE"}
    return _transition(rdir, run)


def repair_stage(rdir: str) -> dict:
    """Reconcile a marker left 'pending' by a crash, from the ticket's own status."""
    marker = read_json(os.path.join(rdir, STAGE_FILE), {}) or {}
    stage = str(marker.get("stage") or "")
    name = STAGE_TICKET.get(stage)
    if not name or marker.get("status") != "pending":
        return {"ok": True, "action": "nothing to repair"}
    status = ticket_states(rdir).get(name)
    final = {"DONE": "done", "BLOCKED": "blocked"}.get(str(status), "open")
    set_stage(rdir, stage, final, marker.get("evidence") or [])
    return {"ok": True, "action": "reconciled", "stage": stage, "status": final}


def board_evidence(rdir: str) -> dict:
    """The board's two recorded events, read from its evidence entries only.

    Searching the whole ticket found the template's own instructions, which is how a
    board with no review at all passed both checks."""
    p = ticket_path(rdir, "12-critic-review.md")
    if not os.path.isfile(p):
        return {"prepared": "", "final": "", "text": ""}
    text = open(p, encoding="utf-8").read()
    t = parse_ticket(text)
    # Only the evidence block counts: the template's instructions are not evidence.
    prepared = next((e for e in t["evidence"]
                     if re.search(r"(?i)\bprepared review\b", e)), "")
    final = next((e for e in t["evidence"]
                  if re.search(r"(?i)\bfinal delivery\b", e)), "")
    return {"prepared": prepared, "final": final, "text": text}


def pre_publish_problems(rdir: str) -> list:
    """Before publishing: tickets 00-10 are finished and 12 has reviewed the prepared
    local artifacts. Ticket 11 is deliberately NOT in this list: it can only close
    after the remote check, so requiring it here would be a circular wait.

    The board records the prepared review in its evidence; the final confirmation is a
    second line written after publication (post_publish_problems)."""
    problems = ticket_problems(rdir, TICKETS[:11] + ["12-critic-review.md"])
    if not board_evidence(rdir)["prepared"]:
        problems.append("ticket 12-critic-review.md records no prepared-review evidence "
                        "entry (a line starting 'prepared review:')")
    return problems


def post_publish_problems(rdir: str) -> list:
    """After publishing: 11 is DONE only with a remote receipt, and 12 records the
    final delivery confirmation."""
    problems = ticket_problems(rdir, ["11-qa-delivery.md", "12-critic-review.md"])
    p = ticket_path(rdir, "11-qa-delivery.md")
    if os.path.isfile(p):
        text = open(p, encoding="utf-8").read()
        if not re.search(r"https://\S+", text):
            problems.append("ticket 11-qa-delivery.md carries no https delivery URL")
        if not re.search(r"\b200\b", text):
            problems.append("ticket 11-qa-delivery.md records no HTTP 200 check")
    if not board_evidence(rdir)["final"]:
        problems.append("ticket 12-critic-review.md has no final-delivery evidence entry "
                        "(a line starting 'final delivery:')")
    return problems


def stage_status(rdir: str) -> dict:
    """The marker, the ticket it owns, and whether they agree."""
    marker = read_json(os.path.join(rdir, STAGE_FILE), {}) or {}
    tickets = ticket_states(rdir)
    stage = str(marker.get("stage") or "")
    name = STAGE_TICKET.get(stage)
    consistent = True
    if name and tickets.get(name) not in (None, "MISSING"):
        consistent = (tickets[name] == "DONE") == (marker.get("status") == "done")
    return {"stage": stage, "status": str(marker.get("status") or ""),
            "ticket": name, "ticket_status": tickets.get(name) if name else None,
            "consistent": consistent, "delivered": delivered(rdir)}


def ticket_states(rdir: str) -> dict:
    out = {}
    for name in TICKETS:
        p = ticket_path(rdir, name)
        if not os.path.isfile(p):
            out[name] = "MISSING"
            continue
        m = re.search(r"(?m)^Status:\s*(\w+)", open(p, encoding="utf-8").read())
        out[name] = m.group(1) if m else "MISSING"
    return out


# ---------------------------------------------------------------------- resume

def stage_of(rdir: str) -> str:
    return str((read_json(os.path.join(rdir, "stage.json"), {}) or {}).get("stage") or "")


def delivered(rdir: str) -> bool:
    """A delivered run has a remote receipt, not just a file in out/.

    A local page passing its codec checks is not a delivery (§D9): the run is only
    delivered when ticket 11 is DONE with an https URL and an HTTP 200 record. A run
    with no tickets at all (a legacy run) keeps the old out/ test."""
    tickets = ticket_states(rdir)
    if not tickets or all(v == "MISSING" for v in tickets.values()):
        out = os.path.join(rdir, OUTDIR)
        if not os.path.isdir(out):
            return False
        return any(n.lower() == "index.html" or n.lower().endswith((".mp4", ".mov", ".webm"))
                   for n in os.listdir(out))
    p = ticket_path(rdir, "11-qa-delivery.md")
    if not os.path.isfile(p):
        return False
    text = open(p, encoding="utf-8").read()
    t = parse_ticket(text)
    if not (t["status"] == "DONE" and re.search(r"https://\S+", text)
            and re.search(r"\b200\b", text)):
        return False
    # ... and the board must have recorded the final confirmation, not just a prepared
    # review of the local files.
    return parse_ticket(board_evidence(rdir)["text"])["status"] == "DONE" \
        and bool(board_evidence(rdir)["final"])


def in_progress(track: str, max_age_hours: float = 12.0, runs_dir: str | None = None):
    """Runs of this track that are not finished, newest first.

    A run with no stage marker but a fresh brief.json counts too: the crash that
    loses the marker is exactly the case a resume exists for. Anything older than
    max_age_hours is history, and a run that already holds a rendered film is
    waiting on a person, not on a retry - neither is work in progress.
    """
    runs_dir = runs_dir or RUNS
    now = datetime.now(timezone.utc).timestamp()
    found = []
    try:
        names = sorted(os.listdir(runs_dir), reverse=True)
    except OSError:
        return found
    for rid in names:
        if rid.startswith(".") or rid.startswith("__"):
            continue
        rdir = os.path.join(runs_dir, rid)
        if not os.path.isdir(rdir):
            continue
        brief = read_json(os.path.join(rdir, "brief.json"), None)
        if not isinstance(brief, dict) or brief.get("track") != track:
            continue
        stage = stage_of(rdir)
        if stage in TERMINAL_STAGES or delivered(rdir):
            continue
        newest = 0.0
        for rel in ("stage.json", "brief.json", "04_draft.json"):
            try:
                newest = max(newest, os.path.getmtime(os.path.join(rdir, rel)))
            except OSError:
                pass
        age_h = (now - newest) / 3600.0 if newest else 1e9
        if age_h > max_age_hours:
            continue
        found.append({"run_id": rid, "stage": stage or "created",
                      "slot": str(brief.get("slot", "")),
                      "idea": str(brief.get("idea", ""))[:80],
                      "age_hours": round(age_h, 2)})
    found.sort(key=lambda r: r["age_hours"])
    return found


def similar_idea(a: str, b: str, threshold: float = 0.55) -> bool:
    """Is the requested work the same work? Token overlap, stopwords dropped."""
    stop = set("the a an of and or to in on for with is are was were be this that it its "
               "what why how when who my your our about into from at as by do does did".split())

    def toks(s):
        return {w for w in re.findall(r"[a-z0-9]+", str(s).lower())
                if len(w) > 2 and w not in stop}

    A, B = toks(a), toks(b)
    if not A or not B:
        return False
    return len(A & B) / min(len(A), len(B)) >= threshold


def canonical_paths(rdir: str) -> dict:
    return {
        "caption": os.path.join(rdir, CAPTION),
        "plan": os.path.join(rdir, PLAN),
        "shots": os.path.join(rdir, SHOTS),
        "voice": os.path.join(rdir, VOICE),
        "words": os.path.join(rdir, WORDS),
        "scenes": os.path.join(rdir, SCENES),
        "out": os.path.join(rdir, OUTDIR),
    }


def main(argv):
    import argparse

    ap = argparse.ArgumentParser(description="run layout, resume and ticket state")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("normalize")
    p.add_argument("run_id")
    p = sub.add_parser("status")
    p.add_argument("run_id")
    p = sub.add_parser("resume")
    p.add_argument("track", nargs="?", default="personal")
    p = sub.add_parser("ticket")
    p.add_argument("run_id")
    p.add_argument("name", help="e.g. 09-video-build.md")
    p.add_argument("status", choices=["OPEN", "DONE", "BLOCKED"])
    p.add_argument("--evidence", action="append", default=[])
    a = ap.parse_args(argv)
    rdir = os.path.join(RUNS, getattr(a, "run_id", "")) if getattr(a, "run_id", "") else ""
    if a.cmd in ("normalize", "status", "ticket") and not os.path.isdir(rdir):
        print(json.dumps({"ok": False, "error": "run not found: " + a.run_id}))
        return 3
    if a.cmd == "normalize":
        res = normalize(rdir)
        print(json.dumps(res, indent=1))
        return 0 if res.get("ok") else 2
    if a.cmd == "status":
        paths = canonical_paths(rdir)
        missing = [k for k, p in paths.items() if k != "out" and not os.path.exists(p)]
        print(json.dumps({"run_id": a.run_id, "stage": stage_of(rdir),
                          "tickets": ticket_states(rdir), "missing": missing}, indent=1))
        return 0
    if a.cmd == "resume":
        print(json.dumps({"track": a.track, "in_progress": in_progress(a.track)}, indent=1))
        return 0
    res = transition_ticket(rdir, a.name, a.status, a.evidence)
    print(json.dumps(res, indent=1))
    return 0 if res.get("ok") else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
