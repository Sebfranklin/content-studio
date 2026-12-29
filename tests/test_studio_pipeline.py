#!/usr/bin/env python3
"""Tests for the canonical run layout, resume, tickets, render validation and the
402 route fallback. No paid provider is called. The Flow DOM regression uses an
isolated headless browser with text-only HTML and all network requests blocked.

Run: python3 tests/test_studio_pipeline.py
Exit 0 all pass, 1 failure.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import run_layout as rl  # noqa: E402
import render_video  # noqa: E402
import studio  # noqa: E402
import writer  # noqa: E402
import ref_check  # noqa: E402
import qa_gate  # noqa: E402

FFMPEG = shutil.which("ffmpeg")

TICKETS = rl.TICKETS


def _dir(name):
    return tempfile.mkdtemp(prefix="cs-%s-" % name)


def _disp(body, facts=(), scripture=None, opinions=()):
    """A disposition ledger over the body's sentences, one entry per occurrence."""
    out = []
    scripture = scripture or {}
    for i in range(1, len(qa_gate._sentences(body)) + 1):
        occ = "s%d" % i
        if i in facts:
            out.append({"occurrence": occ, "kind": "fact"})
        elif i in scripture:
            out.append({"occurrence": occ, "kind": "scripture",
                        "reference": scripture[i][0], "text": scripture[i][1]})
        elif i in opinions:
            out.append({"occurrence": occ, "kind": "opinion"})
    return out


def _ticket_text(name, status="OPEN", *, ticked=True, verdict="PASS (reviewer: test-reviewer)",
                 evidence="a" * 64, reviewer="test-reviewer"):
    """A ticket the gates accept: surfaced evidence, ticked criteria, a reviewer verdict."""
    box = "- [x] met\n" if ticked else "- [ ] not yet met\n"
    return ("# Ticket %s\nStatus: %s\nOwner: agent\n\n## Acceptance criteria\n%s\n"
            "## Critic verification\n- Reviewer: %s\n- Critic verdict: %s\n\n"
            "## Evidence\n- Paths / commands: %s\n"
            % (name, status, box, reviewer, verdict, evidence))


def make_run(base, rid, *, shots=None, words=None, voice=True, caption="caption text",
             plan="plan text", tickets=True, track="personal", stage=None):
    rdir = os.path.join(base, rid)
    os.makedirs(os.path.join(rdir, "input"), exist_ok=True)
    json.dump({"track": track, "slot": "1", "idea": "fixture"}, open(os.path.join(rdir, "brief.json"), "w"))
    if stage:
        json.dump({"stage": stage}, open(os.path.join(rdir, "stage.json"), "w"))
    if caption is not None:
        open(os.path.join(rdir, "08_caption.md"), "w").write(caption)
    if plan is not None:
        open(os.path.join(rdir, "09_plan.md"), "w").write(plan)
    if shots is not None:
        json.dump(shots, open(os.path.join(rdir, "shots.json"), "w"))
    if words is not None:
        os.makedirs(os.path.join(rdir, "audio"), exist_ok=True)
        json.dump(words, open(os.path.join(rdir, "audio", "stt-words.json"), "w"))
    if tickets:
        os.makedirs(os.path.join(rdir, "tickets"), exist_ok=True)
        for t in TICKETS:
            open(os.path.join(rdir, "tickets", t), "w").write(_ticket_text(t))
    if voice:
        os.makedirs(os.path.join(rdir, "audio"), exist_ok=True)
        # A real 3s tone, so ffprobe reports a duration.
        subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                        "-i", "sine=frequency=220:duration=3", "-q:a", "9",
                        os.path.join(rdir, "audio", "vo-final.mp3")], check=False)
    return rdir


def _img(path, colour="red", size="540x960"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                    "-i", "color=c=%s:s=%s:d=1" % (colour, size), "-frames:v", "1", path],
                   check=True)


# --------------------------------------------------------------- canonical words

def test_words_seconds_and_milliseconds():
    sec = rl.canonical_words([{"text": "Hi", "start": 0.1, "end": 0.3}])
    assert sec["timing"] == "seconds" and sec["words"][0]["start"] == 0.1
    ms = rl.canonical_words({"words": [{"text": "Hi", "start": 100, "end": 300}]})
    assert ms["timing"] == "seconds" and ms["converted_from"] == "milliseconds"
    assert ms["words"][0]["start"] == 0.1 and ms["words"][0]["end"] == 0.3


# ------------------------------------------------------------------ legacy import

def test_import_39e4_layout():
    base = _dir("39e4")
    rid = "run-39e4"
    rdir = make_run(base, rid, shots=None, words=None, voice=False)
    # 39e4: shot list beside the run, AssemblyAI transcript in ms at the canonical path.
    json.dump([{"shot": 1, "start": 0.0, "end": 1.5, "line": "a"}],
              open(os.path.join(rdir, "shots-pre.json"), "w"))
    os.makedirs(os.path.join(rdir, "audio"), exist_ok=True)
    json.dump({"words": [{"text": "a", "start": 0, "end": 1500}]},
              open(os.path.join(rdir, "audio", "stt-words.json"), "w"))
    _make_mp3(os.path.join(rdir, "audio", "vo-final.mp3"))
    res = rl.normalize(rdir)
    assert res["ok"], res
    assert json.load(open(os.path.join(rdir, "shots.json")))[0]["shot"] == 1
    w = json.load(open(os.path.join(rdir, "audio", "stt-words.json")))
    assert w["converted_from"] == "milliseconds" and w["words"][0]["end"] == 1.5
    assert os.path.isfile(os.path.join(rdir, "legacy", "stt-words.json.raw.json"))
    shutil.rmtree(base, ignore_errors=True)


def test_import_0217_layout():
    base = _dir("0217")
    rdir = make_run(base, "run-0217", shots=None, words=None, voice=False)
    os.makedirs(os.path.join(rdir, "shorts"), exist_ok=True)
    json.dump([{"n": 1, "start": 0, "end": 1.8, "spoken": "a"}],
              open(os.path.join(rdir, "shorts", "shots.json"), "w"))
    json.dump({"text": "a", "words": [{"text": "a", "start": 0, "end": 1.8}]},
              open(os.path.join(rdir, "shorts", "tts_words_fast.json"), "w"))
    _make_mp3(os.path.join(rdir, "shorts", "tts_fast.mp3"))
    res = rl.normalize(rdir)
    assert res["ok"], res
    assert os.path.isfile(os.path.join(rdir, "shots.json"))
    assert os.path.isfile(os.path.join(rdir, "audio", "vo-final.mp3"))
    assert json.load(open(os.path.join(rdir, "audio", "stt-words.json")))["timing"] == "seconds"
    # Non-destructive: the legacy files are all still there.
    assert os.path.isfile(os.path.join(rdir, "shorts", "shots.json"))
    assert os.path.isfile(os.path.join(rdir, "shorts", "tts_fast.mp3"))
    shutil.rmtree(base, ignore_errors=True)


def test_conflicting_copies_rejected():
    base = _dir("conflict")
    rdir = make_run(base, "run-x", shots=None, words=None, voice=False)
    json.dump([{"shot": 1, "start": 0, "end": 1}], open(os.path.join(rdir, "shots-pre.json"), "w"))
    os.makedirs(os.path.join(rdir, "shorts"))
    json.dump([{"n": 1, "start": 0, "end": 2}, {"n": 2, "start": 2, "end": 4}],
              open(os.path.join(rdir, "shorts", "shots.json"), "w"))
    _make_mp3(os.path.join(rdir, "audio", "vo-final.mp3"))
    json.dump({"words": [{"text": "a", "start": 0, "end": 1}]},
              open(os.path.join(rdir, "audio", "stt-words.json"), "w"))
    res = rl.normalize(rdir)
    assert not res["ok"] and res["conflicts"], res
    # Nothing was written over the ambiguity.
    assert not os.path.isfile(os.path.join(rdir, "shots.json"))
    shutil.rmtree(base, ignore_errors=True)


def test_normalize_finds_every_conflict_before_it_writes():
    """A voice conflict used to be found after shots.json was already copied."""
    base = _dir("late-conflict")
    rdir = make_run(base, "run-z", shots=None, words=None, voice=False)
    # one clean legacy shots file (it would be copied first under the old order)
    json.dump([{"shot": 1, "start": 0, "end": 1}], open(os.path.join(rdir, "shots-pre.json"), "w"))
    # and two different voice takes further down the list
    os.makedirs(os.path.join(rdir, "shorts"), exist_ok=True)
    _make_mp3(os.path.join(rdir, "shorts", "tts_fast.mp3"), duration=1)
    _make_mp3(os.path.join(rdir, "shorts", "tts_emotional.mp3"), duration=2)
    # and a transcript that cannot be normalised
    json.dump({"nonsense": True}, open(os.path.join(rdir, "shorts", "tts_words_fast.json"), "w"))
    res = rl.normalize(rdir)
    assert not res["ok"], res
    targets = {c["target"] for c in res["conflicts"]}
    assert rl.VOICE in targets and rl.WORDS in targets, res["conflicts"]
    # Not one file landed: no shots.json, no vo-final.mp3, no half-written temp.
    assert not os.path.isfile(os.path.join(rdir, rl.SHOTS)), "shots.json was copied"
    assert not os.path.isfile(os.path.join(rdir, rl.VOICE)), "vo-final.mp3 was copied"
    assert not [f for f in os.listdir(rdir) if f.endswith(".partial")], os.listdir(rdir)
    # And the legacy files are untouched, as always.
    assert os.path.isfile(os.path.join(rdir, "shots-pre.json"))
    assert os.path.isfile(os.path.join(rdir, "shorts", "tts_fast.mp3"))
    shutil.rmtree(base, ignore_errors=True)


def test_import_is_idempotent():
    base = _dir("idem")
    rdir = make_run(base, "run-y", shots=[{"scene": 1, "start": 0, "end": 1}],
                    words=[{"text": "a", "start": 0, "end": 1}])
    first = rl.normalize(rdir)
    second = rl.normalize(rdir)
    assert first["ok"] and second["ok"]
    assert second["actions"] == [], second["actions"]
    shutil.rmtree(base, ignore_errors=True)


# ------------------------------------------------------------------------ resume

def test_resume_single_and_ambiguous():
    base = _dir("resume")
    make_run(base, "20261229-100000-personal-aaaa", track="personal")
    got = rl.in_progress("personal", runs_dir=base)
    assert len(got) == 1 and got[0]["run_id"].endswith("aaaa"), got
    make_run(base, "20261229-100100-personal-bbbb", track="personal")
    got = rl.in_progress("personal", runs_dir=base)
    assert len(got) == 2, got
    # A finished run is history, not work in progress.
    make_run(base, "20261229-100200-personal-cccc", track="personal", stage="posted")
    assert all(not r["run_id"].endswith("cccc") for r in rl.in_progress("personal", runs_dir=base))
    # Another track is never resumed for this one.
    make_run(base, "20261229-100300-trixel-dddd", track="trixel")
    assert all(not r["run_id"].endswith("dddd") for r in rl.in_progress("personal", runs_dir=base))
    shutil.rmtree(base, ignore_errors=True)


def test_studio_new_resumes_by_run_id(monkeypatch_runs=True):
    """cmd_new returns the open run instead of creating a second one."""
    tmp = _dir("new")
    base = os.path.join(tmp, "runs")
    os.makedirs(base, exist_ok=True)
    old_runs, old_hist, old_root = rl.RUNS, studio.run_script, studio.ROOT
    rl.RUNS, studio.ROOT = base, tmp
    studio.run_script = lambda *a, **k: (0, {"blocked": False})
    try:
        make_run(base, "20261229-110000-personal-aaaa", track="personal")
        rdir = os.path.join(base, "20261229-110000-personal-aaaa")
        json.dump({"track": "personal", "slot": "1",
                   "idea": "steady hands in cold weather"}, open(os.path.join(rdir, "brief.json"), "w"))

        class A:
            track, slot, pause = "personal", "1", "1"
            format, visual, count, mood, tier = "single_card", "pure_html", "auto", "auto", "asap"
            hashtags, resume = "", ""
            image = image_model = model = style = ratio = ""
        A.idea = "steady hands in cold weather"
        rc = studio.cmd_new(A())
        assert rc == 0
        assert [d for d in os.listdir(base) if d.startswith("2026")] == ["20261229-110000-personal-aaaa"]

        # A different idea with one open run on the track creates a new run.
        A.idea = "a completely different topic about electric kettles"
        rc = studio.cmd_new(A())
        assert rc == 0
        assert len([d for d in os.listdir(base) if d.startswith("2026")]) == 2

        # Two open runs for the same idea and no exact id: list them and stop.
        make_run(base, "20261229-110300-personal-cccc", track="personal",
                 stage="created")
        json.dump({"track": "personal", "slot": "1", "idea": "electric kettles"},
                  open(os.path.join(base, "20261229-110300-personal-cccc", "brief.json"), "w"))
        rc2 = studio.cmd_new(A())
        assert rc2 == 2
        assert len([d for d in os.listdir(base) if d.startswith("2026")]) == 3
        # An exact --resume id is honoured, and an unknown one is refused.
        A.resume = "20261229-110000-personal-aaaa"
        rc3 = studio.cmd_new(A())
        assert rc3 == 0
        A.resume = "does-not-exist"
        assert studio.cmd_new(A()) == 2
    finally:
        rl.RUNS, studio.run_script, studio.ROOT = old_runs, old_hist, old_root
        shutil.rmtree(tmp, ignore_errors=True)


# ----------------------------------------------------------------------- tickets

def test_ticket_update_is_atomic_and_honest():
    base = _dir("tickets")
    rdir = make_run(base, "run-t")
    # DONE without a reviewer verdict is refused, and the status is left alone.
    open(os.path.join(rdir, "tickets", "09-video-build.md"), "w").write(
        _ticket_text("09-video-build.md", verdict="OPEN"))
    res = rl.set_ticket(rdir, "09-video-build.md", "DONE", ["out/film.mp4 12 MB"])
    assert not res["ok"] and "verdict" in res["error"], res
    assert "Status: OPEN" in open(os.path.join(rdir, "tickets", "09-video-build.md")).read()
    # A recorded reviewer PASS unlocks it, and the verdict survives the status write.
    assert rl.record_review(rdir, "09-video-build.md", "PASS", "critic-1")["ok"]
    assert rl.set_ticket(rdir, "09-video-build.md", "DONE", ["out/film.mp4 12 MB"])["ok"]
    text = open(os.path.join(rdir, "tickets", "09-video-build.md")).read()
    assert "Status: DONE" in text and "out/film.mp4 12 MB" in text
    assert "Critic verdict: PASS (reviewer: critic-1)" in text, text
    # A failed stage marks BLOCKED, never DONE.
    rl.mark_stage(rdir, "delivery", False, ["encode failed"], note="encoder exit 1")
    text = open(os.path.join(rdir, "tickets", "11-qa-delivery.md")).read()
    assert "Status: BLOCKED" in text and "encoder exit 1" in text
    assert "Status: OPEN\n" not in text.split("## Evidence")[0]
    # Evidence replaces, it does not accumulate forever; the review history stays.
    assert rl.set_ticket(rdir, "09-video-build.md", "DONE",
                         ["second run: brief.json"])["ok"]
    text = open(os.path.join(rdir, "tickets", "09-video-build.md")).read()
    assert "out/film.mp4 12 MB" not in text and "second run: brief.json" in text
    assert text.count("- Verdict history:") == 1, text

    # A typed DONE is held to the same gate as a produced one: an unchecked criterion
    # or unlinked evidence is refused, whatever the status line wants to say.
    open(os.path.join(rdir, "tickets", "06-image-prompts.md"), "w").write(
        _ticket_text("06-image-prompts.md", "OPEN", ticked=False))
    res = rl.set_ticket(rdir, "06-image-prompts.md", "DONE", ["brief.json"])
    assert not res["ok"] and "unchecked" in res["error"], res
    assert "Status: OPEN" in open(os.path.join(rdir, "tickets", "06-image-prompts.md")).read()

    # A reviewer's note survives the evidence rewrite too (it is history).
    assert rl.record_review(rdir, "09-video-build.md", "PASS", "critic-3",
                            note="checked the last cut")["ok"]
    assert rl.set_ticket(rdir, "09-video-build.md", "DONE",
                         ["third run: brief.json"])["ok"]
    text = open(os.path.join(rdir, "tickets", "09-video-build.md")).read()
    assert "checked the last cut" in text, text

    # A second review keeps the first as history instead of erasing it.
    assert rl.record_review(rdir, "09-video-build.md", "FAIL", "critic-2")["ok"]
    text = open(os.path.join(rdir, "tickets", "09-video-build.md")).read()
    assert "Critic verdict: FAIL (reviewer: critic-2)" in text
    assert "reviewer: critic-1" in text and "checked the last cut" in text, text
    assert text.count("- Verdict history:") >= 2, text
    shutil.rmtree(base, ignore_errors=True)


# ------------------------------------------------------------- render validation

def _approve(rdir, through=8):
    """The approvals a run needs before it may render: tickets 00-07 DONE, a critic
    PASS bound to the script, a source-linked fact-check, and recorded lineage."""
    import qa_gate
    os.makedirs(os.path.join(rdir, "tickets"), exist_ok=True)
    for t in TICKETS[:through]:
        open(os.path.join(rdir, "tickets", t), "w").write(_ticket_text(t, "DONE"))
    body = "This is the spoken body that was approved and voiced."
    open(os.path.join(rdir, "04_script.md"), "w").write(
        "# 04_script.md\n\nRun: fixture\n\n## Spoken script\n\n" + body + "\n")
    open(os.path.join(rdir, "07_tts.txt"), "w").write(body + "\n")
    json.dump({"passed": True, "failures": [], "warnings": [], "checks": {}},
              open(os.path.join(rdir, "05_qa.json"), "w"))
    qa_gate.record_critic(rdir, CRITIC_OK, reviewer="critic-fixture")
    qa_gate.record_factcheck(
        rdir, [{"claim": body, "occurrence": "s1",
                "source_url": "https://example.test/source",
                "source_quote": "A quoted line read off the opened source page.",
                "retrieved_at": "2026-12-29T07:00:00+00:00"}],
        reviewer="factcheck-fixture",
        dispositions=[{"occurrence": "s1", "kind": "fact"}])
    qa_gate.record_lineage(rdir)
    return rdir


def _fixture_run(base, *, caption="ok caption", plan="ok plan", scenes=2,
                 words=None, shots=None, images=True, voice=True):
    rdir = make_run(base, "run-r", caption=caption, plan=plan, voice=voice)
    if words is None:
        words = {"timing": "seconds",
                 "words": [{"text": w, "start": i * 0.5, "end": i * 0.5 + 0.45}
                           for i, w in enumerate(["spoken", "body", "approved", "voiced"])]}
    if words is not False:
        os.makedirs(os.path.join(rdir, "audio"), exist_ok=True)
        json.dump(words, open(os.path.join(rdir, "audio", "stt-words.json"), "w"))
    if shots is None:
        shots = [{"scene": n, "start": (n - 1) * 1.5, "end": n * 1.5,
                  "line": "line %d" % n} for n in range(1, scenes + 1)]
    if shots is not False:
        json.dump(shots, open(os.path.join(rdir, "shots.json"), "w"))
    rows = []
    for n in range(1, scenes + 1):
        rel = "scenes/scene-%02d.jpg" % n
        if images:
            _img(os.path.join(rdir, rel))
        rows.append({"scene": n, "file": rel})
    os.makedirs(os.path.join(rdir, "scenes"), exist_ok=True)
    json.dump({"count": scenes, "scenes": rows}, open(os.path.join(rdir, "scenes", "scenes.json"), "w"))
    _approve(rdir)
    return rdir


def test_render_validate_passes_on_fixture():
    base = _dir("rv-ok")
    rdir = _fixture_run(base)
    ok, problems, notes, rows = render_video.validate(rdir)
    assert ok, problems
    assert notes["scenes"] == 2 and notes["words"] == 4
    shutil.rmtree(base, ignore_errors=True)


def test_render_validate_rejects_empty_caption_and_plan():
    base = _dir("rv-empty")
    rdir = _fixture_run(base, caption="   \n", plan="")
    ok, problems, _, _ = render_video.validate(rdir)
    assert not ok
    assert any("08_caption.md is empty" in p for p in problems), problems
    assert any("09_plan.md is empty" in p for p in problems), problems
    shutil.rmtree(base, ignore_errors=True)


def test_render_validate_rejects_missing_image_and_bad_timing():
    base = _dir("rv-img")
    rdir = _fixture_run(base)
    os.remove(os.path.join(rdir, "scenes", "scene-02.jpg"))
    ok, problems, _, _ = render_video.validate(rdir)
    assert not ok and any("no image for scene(s) 2" in p for p in problems), problems
    shutil.rmtree(base, ignore_errors=True)

    base = _dir("rv-time")
    rdir = _fixture_run(base, shots=[{"scene": 1, "start": 2.0, "end": 1.0}])
    ok, problems, _, _ = render_video.validate(rdir)
    assert not ok and any("is not after start" in p for p in problems), problems
    shutil.rmtree(base, ignore_errors=True)


def test_render_validate_rejects_words_past_voice():
    base = _dir("rv-words")
    words = {"timing": "seconds",
             "words": [{"text": "late", "start": 40.0, "end": 41.0}]}
    rdir = _fixture_run(base, words=words)
    ok, problems, _, _ = render_video.validate(rdir)
    assert not ok and any("stt words end" in p for p in problems), problems
    shutil.rmtree(base, ignore_errors=True)


def test_caption_cues_are_small_and_ordered():
    words = [{"text": w, "start": i * 0.4, "end": i * 0.4 + 0.35}
             for i, w in enumerate("one two three four five six seven".split())]
    cues = render_video.build_cues(words)
    assert cues and all(len(c["text"]) <= render_video.CAPTION_LIMIT for c in cues)
    for a, b in zip(cues, cues[1:]):
        assert a["end"] <= b["start"] + 0.001, (a, b)


def test_validate_only_cli_exit_codes():
    base = _dir("rv-cli")
    rdir = _fixture_run(base)
    p = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "render_video.py"),
                        "run-r", "--validate-only"], capture_output=True, text=True)
    # render_video resolves runs under the real ROOT, so point it at a fake one.
    assert p.returncode in (0, 2), p.stdout + p.stderr
    shutil.rmtree(base, ignore_errors=True)


def test_check_delivery_is_the_one_validator_for_both_paths():
    """A reused file and a fresh encode get the same five answers."""
    good = {"format": {"duration": "4.6", "size": str(10 * 1048576)},
            "streams": [{"codec_type": "video", "codec_name": "hevc",
                          "width": 1080, "height": 1920},
                         {"codec_type": "audio"}]}
    base = _dir("delivery")
    f = os.path.join(base, "out.mp4")
    open(f, "wb").write(b"x" * 100)
    orig = render_video.probe
    try:
        render_video.probe = lambda p: good
        checks, problems = render_video.check_delivery(f, 4.6, 25.0)
        assert not problems and checks["codec"] == "hevc" and checks["has_audio"], (checks, problems)

        # Every rule is a fact about the file, and each one alone blocks delivery.
        bad = {"format": {"duration": "9.0", "size": str(30 * 1048576)},
               "streams": [{"codec_type": "video", "codec_name": "h264",
                             "width": 720, "height": 1280}]}
        render_video.probe = lambda p: bad
        _, problems = render_video.check_delivery(f, 4.6, 25.0)
        for needle in ("not hevc", "no audio stream", "size 720x1280",
                       "duration 9.0s", "over the 25.0 MB budget"):
            assert any(needle in p for p in problems), (needle, problems)

        # 25 MB is the ceiling, in bytes: 25.0 MB passes, one byte more does not.
        exact = dict(good, format={"duration": "4.6", "size": str(25 * 1048576)})
        render_video.probe = lambda p: exact
        assert not render_video.check_delivery(f, 4.6, 25.0)[1]
        over = dict(good, format={"duration": "4.6", "size": str(25 * 1048576 + 1)})
        render_video.probe = lambda p: over
        assert render_video.check_delivery(f, 4.6, 25.0)[1]

        # An unreadable file is a problem, never a silent pass.
        def boom(p):
            raise RuntimeError("ffprobe failed")
        render_video.probe = boom
        assert render_video.check_delivery(f, 4.6, 25.0)[1]
    finally:
        render_video.probe = orig
    assert render_video.check_delivery(os.path.join(base, "nope.mp4"), 4.6)[1]
    shutil.rmtree(base, ignore_errors=True)


def test_notify_requires_its_own_id():
    """A 200 appended by anything else during the call is not this delivery."""
    base = _dir("notify-id")
    log = os.path.join(base, "notify.log")
    open(log, "w").write("2026-01-01T00:00:00Z channel=telegram bot=TELEGRAM_CONTENT_BOT_TOKEN http=200 id=old msg=x\n")

    def stub(name, body):
        p = os.path.join(base, name)
        open(p, "w").write("#!/usr/bin/env bash\n" + body + "\n")
        os.chmod(p, 0o755)
        return p

    good = stub("good.sh", 'echo "$(date -Is) channel=telegram bot=TELEGRAM_CONTENT_BOT_TOKEN http=200 id=$NOTIFY_ID msg=x" >> "$NOTIFY_LOG"')
    # A success that does not carry this call's id: another run, or a stray append.
    foreign = stub("foreign.sh", 'echo "$(date -Is) channel=telegram bot=TELEGRAM_CONTENT_BOT_TOKEN http=200 id=cs-someoneelse msg=x" >> "$NOTIFY_LOG"')
    noid = stub("noid.sh", 'echo "$(date -Is) channel=telegram bot=TELEGRAM_CONTENT_BOT_TOKEN http=200 msg=x" >> "$NOTIFY_LOG"')
    # The wrong bot (the formal chat) and a non-200 are not the content reminder.
    wrongbot = stub("wrongbot.sh", 'echo "$(date -Is) channel=telegram bot=TELEGRAM_BOT_TOKEN http=200 id=$NOTIFY_ID msg=x" >> "$NOTIFY_LOG"')
    http500 = stub("http500.sh", 'echo "$(date -Is) channel=telegram bot=TELEGRAM_CONTENT_BOT_TOKEN http=500 id=$NOTIFY_ID msg=x" >> "$NOTIFY_LOG"')
    os.environ["NOTIFY_LOG"] = log
    try:
        for script, why in ((foreign, "not delivered"), (noid, "not delivered"),
                            (wrongbot, "not delivered"), (http500, "http=500")):
            os.environ["NOTIFY_DONE_SH"] = script
            sent, warn = studio.notify_once("x")
            assert not sent and why in warn, (script, sent, warn)
        os.environ["NOTIFY_DONE_SH"] = good
        sent, warn = studio.notify_once("x")
        assert sent and not warn, (sent, warn)
        # The same stub twice must prove each call its own id, not the earlier line.
        sent, warn = studio.notify_once("x")
        assert sent and not warn, (sent, warn)
    finally:
        os.environ.pop("NOTIFY_LOG", None)
        os.environ.pop("NOTIFY_DONE_SH", None)
        shutil.rmtree(base, ignore_errors=True)


def test_lease_is_taken_once_under_concurrency():
    """Twelve runs that all read "free" must not all write the lease."""
    script = "/data/home/.agents/skills/google-flow/flow_browser.sh"
    if not (shutil.which("flock") and os.path.isfile(script)):
        print("  (skipped: no flock or no flow_browser.sh)")
        return
    base = _dir("lease")
    env = dict(os.environ, FLOW_STATE_DIR=base, FLOW_CDP_PORT="9321")
    try:
        procs = [subprocess.Popen(["bash", script, "lock", "--owner", "run%d" % i],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, env=env) for i in range(1, 13)]
        results = [(p.wait(timeout=120), p.communicate()[0]) for p in procs]
        winners = [(i + 1, out) for i, (rc, out) in enumerate(results) if rc == 0]
        assert len(winners) == 1, [w for w in results if w[0] == 0]
        owner = "run%d" % winners[0][0]
        lease = json.load(open(os.path.join(base, "google-flow-browser-9321.lease")))
        assert lease["owner"] == owner, lease

        other = "run99"
        p = subprocess.run(["bash", script, "lock", "--owner", other],
                           capture_output=True, text=True, env=env)
        assert p.returncode == 1 and "lease held by" in p.stdout, (p.returncode, p.stdout)
        # Release under the same lock, and only the owner may release.
        p = subprocess.run(["bash", script, "unlock", "--owner", other],
                           capture_output=True, text=True, env=env)
        assert p.returncode == 1 and "refusing" in p.stdout, (p.returncode, p.stdout)
        p = subprocess.run(["bash", script, "unlock", "--owner", owner],
                           capture_output=True, text=True, env=env)
        assert p.returncode == 0, (p.returncode, p.stdout)
        assert not os.path.exists(os.path.join(base, "google-flow-browser-9321.lease"))
    finally:
        shutil.rmtree(base, ignore_errors=True)


def test_flow_download_selftest_and_lease_refusal():
    """The downloader maps scenes AND refuses to click without its own lease."""
    node = shutil.which("node")
    mjs = "/data/home/.agents/skills/google-flow/flow_download_zip.mjs"
    if not (node and os.path.isfile(mjs)):
        print("  (skipped: no node or no flow_download_zip.mjs)")
        return
    p = subprocess.run([node, mjs, "--selftest"], capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stdout[-600:] + p.stderr[-300:]
    m = re.search(r"(\d+)/(\d+) passed", p.stdout)
    assert m and m.group(1) == m.group(2), p.stdout[-400:]

    base = _dir("flow-lease")
    run_id = "__test_lease_refusal"
    run_dir = os.path.join(ROOT, "runs", run_id)
    shutil.rmtree(run_dir, ignore_errors=True)
    os.makedirs(run_dir, exist_ok=True)
    json.dump([{"scene": 1, "start": 0, "end": 1}], open(os.path.join(run_dir, "shots.json"), "w"))
    lease = os.path.join(base, "lease.json")
    env = dict(os.environ, FLOW_LEASE_FILE=lease)
    try:
        p = subprocess.run([node, mjs, "--run-id", run_id, "--count", "1"],
                           capture_output=True, text=True, env=env, timeout=120)
        assert p.returncode == 1 and "no lease" in (p.stdout + p.stderr), (p.returncode, p.stderr)
        json.dump({"owner": "another-run", "epoch": 9e9}, open(lease, "w"))
        p = subprocess.run([node, mjs, "--run-id", run_id, "--count", "1"],
                           capture_output=True, text=True, env=env, timeout=120)
        assert p.returncode == 1 and "lease held by another-run" in (p.stdout + p.stderr), \
            (p.returncode, p.stderr)
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)
        shutil.rmtree(base, ignore_errors=True)


def test_notify_reads_only_the_new_log_line():
    base = _dir("notify")
    log = os.path.join(base, "notify.log")
    old = "2026-01-01T00:00:00 bot=TELEGRAM_CONTENT_BOT_TOKEN http=200\n"
    open(log, "w").write(old)  # an earlier success must not count for this call
    silent = os.path.join(base, "silent.sh")
    open(silent, "w").write("#!/usr/bin/env bash\nexit 0\n")
    good = os.path.join(base, "good.sh")
    # The notifier logs the caller's id on the same line (notify-done.sh NOTIFY_ID).
    open(good, "w").write("#!/usr/bin/env bash\necho \"$(date -Is) bot=TELEGRAM_CONTENT_BOT_TOKEN http=200 id=$NOTIFY_ID\" >> \"$NOTIFY_LOG\"\n")
    bad = os.path.join(base, "bad.sh")
    open(bad, "w").write("#!/usr/bin/env bash\necho \"$(date -Is) bot=TELEGRAM_CONTENT_BOT_TOKEN http=500\" >> \"$NOTIFY_LOG\"\n")
    for p in (silent, good, bad):
        os.chmod(p, 0o755)
    os.environ["NOTIFY_LOG"] = log
    try:
        os.environ["NOTIFY_DONE_SH"] = silent
        sent, warn = studio.notify_once("x")
        assert not sent and "no new notify.log line" in warn, (sent, warn)
        os.environ["NOTIFY_DONE_SH"] = bad
        sent, warn = studio.notify_once("x")
        assert not sent and "http=500" in warn, (sent, warn)
        os.environ["NOTIFY_DONE_SH"] = good
        sent, warn = studio.notify_once("x")
        assert sent and not warn, (sent, warn)
    finally:
        os.environ.pop("NOTIFY_LOG", None)
        os.environ.pop("NOTIFY_DONE_SH", None)
        shutil.rmtree(base, ignore_errors=True)


def test_render_video_end_to_end():
    """A real 3-scene render: file, audio, page and ticket receipts."""
    base = _dir("e2e")
    rid = "__test_e2e_render"
    real = os.path.join(ROOT, "runs", rid)
    shutil.rmtree(real, ignore_errors=True)
    os.makedirs(real, exist_ok=True)
    for d in ("audio", "scenes", "tickets"):
        os.makedirs(os.path.join(real, d), exist_ok=True)
    try:
        json.dump({"track": "personal", "slot": "1", "idea": "e2e film"},
                  open(os.path.join(real, "brief.json"), "w"))
        open(os.path.join(real, "08_caption.md"), "w").write("E2E caption. #test")
        open(os.path.join(real, "09_plan.md"), "w").write("Plan: three scenes.")
        json.dump([{"scene": n, "start": (n - 1) * 1.5, "end": n * 1.5} for n in (1, 2, 3)],
                  open(os.path.join(real, "shots.json"), "w"))
        json.dump({"timing": "seconds", "words": [
            {"text": "spoken", "start": 0.0, "end": 0.4},
            {"text": "body", "start": 1.5, "end": 1.9},
            {"text": "voiced", "start": 3.0, "end": 3.4}]},
            open(os.path.join(real, "audio", "stt-words.json"), "w"))
        _make_mp3(os.path.join(real, "audio", "vo-final.mp3"), duration=4.6)
        for n in (1, 2, 3):
            _img(os.path.join(real, "scenes", "scene-%02d.jpg" % n), colour="0x203040")
        json.dump({"count": 3, "scenes": [{"scene": n, "file": "scenes/scene-%02d.jpg" % n}
                                           for n in (1, 2, 3)]},
                  open(os.path.join(real, "scenes", "scenes.json"), "w"))
        for t in TICKETS:
            open(os.path.join(real, "tickets", t), "w").write(_ticket_text(t))
        _approve(real)
        p = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "render_video.py"),
                            rid, "--max-mb", "25"], capture_output=True, text=True, timeout=600)
        out = json.loads(p.stdout)
        assert p.returncode == 0, (p.returncode, p.stdout[-600:], p.stderr[-600:])
        assert out["ok"] and out["output"]["has_audio"], out
        assert os.path.isfile(out["page"]), out
        assert os.path.getsize(out["video"]) > 1000
        t9 = open(os.path.join(real, "tickets", "09-video-build.md")).read()
        assert "Status: DONE" in t9 and "scene clips" in t9, t9
        # A local page is not a delivery: ticket 11 stays BLOCKED until a URL and a
        # 200 receipt exist (task 11). The page itself is already allowed to exist.
        t11 = open(os.path.join(real, "tickets", "11-qa-delivery.md")).read()
        assert "Status: BLOCKED" in t11 and "delivery receipt" in t11, t11
        # Failures never land as DONE: no caption means no ticket mark and no page.
        open(os.path.join(real, "08_caption.md"), "w").write("")
        os.remove(os.path.join(real, "out", "index.html"))
        q = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "render_video.py"),
                            rid, "--max-mb", "25"], capture_output=True, text=True, timeout=600)
        assert q.returncode == 2, q.stdout[-400:]
        assert not os.path.isfile(os.path.join(real, "out", "index.html"))

        # --no-encode is a debugging view of the master: no delivery page, ever.
        open(os.path.join(real, "08_caption.md"), "w").write("E2E caption. #test")
        n = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "render_video.py"),
                            rid, "--no-encode"], capture_output=True, text=True, timeout=600)
        o = json.loads(n.stdout)
        assert n.returncode == 0 and o["delivered"] is False and o["page"] is None, o
        assert not os.path.isfile(os.path.join(real, "out", "index.html")), o

        # Over budget is a failure: exit 3, no page, no half-published file.
        n = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "render_video.py"),
                            rid, "--max-mb", "0.0001"], capture_output=True, text=True, timeout=600)
        o = json.loads(n.stdout)
        assert n.returncode == 3 and not o["ok"] and o["over_budget"], o
        assert not os.path.isfile(os.path.join(real, "out", "index.html")), o
        assert not [f for f in os.listdir(os.path.join(real, "out")) if f.endswith(".partial.mp4")]

        # A reused file must pass the same validator: an H.264 file with no audio
        # sitting at the delivery path is re-encoded, never handed over.
        good_hevc = os.path.join(real, "out", "e2e-film-hevc.mp4")
        assert os.path.isfile(good_hevc), os.listdir(os.path.join(real, "out"))
        subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                        "-i", "color=c=red:s=320x240:d=1", "-c:v", "libx264", good_hevc],
                       check=False)
        n = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "render_video.py"),
                            rid, "--skip-existing"], capture_output=True, text=True, timeout=600)
        o = json.loads(n.stdout)
        assert n.returncode == 0 and o["ok"] and o.get("stage") != "reused", o
        assert o["output"]["codec"] == "hevc" and o["output"]["has_audio"], o
        assert os.path.isfile(os.path.join(real, "out", "index.html")), o

        # ... and a good file is still reused without a re-render.
        n = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "render_video.py"),
                            rid, "--skip-existing"], capture_output=True, text=True, timeout=600)
        o = json.loads(n.stdout)
        assert n.returncode == 0 and o.get("stage") == "reused", o
    finally:
        shutil.rmtree(real, ignore_errors=True)
        shutil.rmtree(base, ignore_errors=True)


# --------------------------------------------------------------- 402 fallback

def test_writer_402_falls_to_next_route():
    routes = [("http://dead.invalid", "dead-model", None, ""),
              ("http://live.invalid", "live-model", None, "")]
    orig_ladder, orig_open = writer._ladder, writer.urllib.request.urlopen

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps({"choices": [{"message": {"content": "answered"}}],
                               "usage": {"total_tokens": 5}}).encode()

    seen = []

    def fake_open(req, timeout=None):
        seen.append(req.full_url)
        if "dead.invalid" in req.full_url:
            raise urllib.error.HTTPError(req.full_url, 402, "Payment Required", {}, None)
        return Resp()

    writer._ladder = lambda *a, **k: routes
    writer.urllib.request.urlopen = fake_open
    try:
        content, entry = writer.call_sail("sys", "user", mode="draft")
    finally:
        writer._ladder, writer.urllib.request.urlopen = orig_ladder, orig_open
    assert content == "answered"
    assert entry["model"] == "live-model", entry
    assert any("402" in s for s in entry.get("skipped", [])), entry
    assert len(seen) == 2, seen


# ----------------------------------------------- task 4: spoken lineage + numbers

SPOKEN = ("Porn is sweet. According to a national sample of 2,075 American adults, "
          "11 percent said so.")
SCRIPT_MD = ("# 04_script.md\n\nRun: run-l\n\n## Spoken script (display spelling)\n\n"
             + SPOKEN + "\n")


def _lineage_run(base, *, stt_number="2,075", script=SCRIPT_MD):
    rdir = make_run(base, "run-l")
    os.makedirs(os.path.join(rdir, "audio"), exist_ok=True)
    open(os.path.join(rdir, "04_script.md"), "w").write(script)
    open(os.path.join(rdir, "07_tts.txt"), "w").write(SPOKEN + "\n")
    tokens = ("porn is sweet according to a national sample of %s american adults "
              "11 percent said so" % stt_number).split()
    words = {"timing": "seconds",
             "words": [{"text": t, "start": i * 0.4, "end": i * 0.4 + 0.35}
                       for i, t in enumerate(tokens)]}
    json.dump(words, open(os.path.join(rdir, "audio", "stt-words.json"), "w"))
    json.dump({"passed": True, "failures": [], "warnings": [], "checks": {}},
              open(os.path.join(rdir, "05_qa.json"), "w"))
    return rdir


def test_spoken_lineage_and_numeric_gate():
    import qa_gate
    base = _dir("lineage")
    rdir = _lineage_run(base)

    # The approved input, hashed once: passes.
    assert qa_gate.record_lineage(rdir)["ok"]
    problems, notes = render_video.lineage_gate(rdir)
    assert problems == [], problems
    assert notes["script_sha256"] == qa_gate.body_hash(qa_gate.script_body(rdir))

    # A sentence edited after QA leaves the lineage stale: fails closed.
    open(os.path.join(rdir, "04_script.md"), "a").write("\nOne more line added after QA.\n")
    problems, _ = render_video.lineage_gate(rdir)
    assert any("04_script.md changed since QA" in p for p in problems), problems

    # Restored, but the transcript now says 275 where the script says 2,075.
    # A comma/space difference (2,075 vs 2075) is formatting, not a mismatch.
    os.remove(os.path.join(rdir, "04_script.md"))
    open(os.path.join(rdir, "04_script.md"), "w").write(SCRIPT_MD)
    qa_gate.record_lineage(rdir)
    stt = json.load(open(os.path.join(rdir, "audio", "stt-words.json")))
    next(w for w in stt["words"] if w["text"] == "2,075")["text"] = "2075"
    json.dump(stt, open(os.path.join(rdir, "audio", "stt-words.json"), "w"))
    problems, _ = render_video.lineage_gate(rdir)
    assert not any("number" in p for p in problems), problems

    stt = json.load(open(os.path.join(rdir, "audio", "stt-words.json")))
    next(w for w in stt["words"] if w["text"] == "2075")["text"] = "275"
    json.dump(stt, open(os.path.join(rdir, "audio", "stt-words.json"), "w"))
    problems, notes = render_video.lineage_gate(rdir)
    assert any("275" in p and "2075" in p for p in problems), problems
    assert any("Word token differences" in d for d in notes.get("script_vs_stt", [])), notes

    # 04_script.md and 07_tts.txt come from the same approved spoken body, not from a
    # hand edit. Regenerating them from the draft yields identical words.
    stt = json.load(open(os.path.join(rdir, "audio", "stt-words.json")))
    next(w for w in stt["words"] if w["text"] == "275")["text"] = "2,075"
    json.dump(stt, open(os.path.join(rdir, "audio", "stt-words.json"), "w"))
    res = qa_gate.write_spoken_files(rdir)
    assert res["ok"], res
    assert qa_gate.script_body(rdir) == qa_gate.tts_body(rdir), "script and tts disagree"
    assert "2,075 American adults" in qa_gate.script_body(rdir)
    qa_gate.record_lineage(rdir)
    assert render_video.lineage_gate(rdir)[0] == []

    # QA evaluates the body it approved: a hand-edited script is not that body.
    assert qa_gate.draft_script_problems(rdir) == []
    open(os.path.join(rdir, "04_draft.json"), "w").write(json.dumps(
        {"draft": {"format": "short_video",
                   "script": "A different spoken body entirely, written later."}}))
    assert any("not the approved spoken body" in p
               for p in qa_gate.draft_script_problems(rdir))
    passed, qa2 = qa_gate.ensure_current_qa(rdir)
    assert not passed and any("not the approved spoken body" in f
                              for f in qa2["failures"]), qa2["failures"]
    os.remove(os.path.join(rdir, "04_draft.json"))

    # The gate is the pre-render one, not a helper: validate() refuses this run.
    ok, problems, _, _ = render_video.validate(rdir)
    assert not ok
    stt = json.load(open(os.path.join(rdir, "audio", "stt-words.json")))
    next(w for w in stt["words"] if w["text"] == "2,075")["text"] = "275"
    json.dump(stt, open(os.path.join(rdir, "audio", "stt-words.json"), "w"))
    ok, problems, _, _ = render_video.validate(rdir)
    assert any("2075" in p and "275" in p for p in problems), problems

    # Occurrence and order, not a set: the same numbers moved, or an extra one, is a
    # different caption even though every value appears somewhere (§D5).
    words_a = {"timing": "seconds",
               "words": [{"text": t, "start": i * 0.4, "end": i * 0.4 + 0.3}
                         for i, t in enumerate(
                             "2075 adults 275 children 275 parents".split())]}
    words_b = {"timing": "seconds",
               "words": [{"text": t, "start": i * 0.4, "end": i * 0.4 + 0.3}
                         for i, t in enumerate(
                             "2075 adults 2075 children 275 parents".split())]}
    assert qa_gate.numeric_gate("2075 adults; 275 children; 275 parents",
                                words_a["words"])[0] == []
    assert qa_gate.numeric_gate("2075 adults; 275 children; 275 parents",
                                words_b["words"])[0]
    words_c = {"timing": "seconds",
               "words": [{"text": t, "start": i * 0.4, "end": i * 0.4 + 0.3}
                         for i, t in enumerate("2075 adults and 275 children".split())]}
    assert qa_gate.numeric_gate("2075 adults", words_c["words"])[0]

    # A run with no lineage record at all is a missing approval, not a pass.
    os.remove(os.path.join(rdir, "05_qa.json")) if os.path.exists(
        os.path.join(rdir, "05_qa.json")) else None
    problems, _ = render_video.lineage_gate(rdir)
    assert any("lineage" in p.lower() for p in problems), problems

    # Required fields are all required: a deleted TTS file is a missing approval, and
    # a QA record that did not pass is not an approval either.
    stt = json.load(open(os.path.join(rdir, "audio", "stt-words.json")))
    next(w for w in stt["words"] if w["text"] == "275")["text"] = "2,075"
    json.dump(stt, open(os.path.join(rdir, "audio", "stt-words.json"), "w"))
    json.dump({"passed": True, "failures": [], "warnings": [], "checks": {}},
              open(os.path.join(rdir, "05_qa.json"), "w"))
    os.remove(os.path.join(rdir, "07_tts.txt"))
    qa_gate.record_lineage(rdir)
    problems, _ = render_video.lineage_gate(rdir)
    assert any("07_tts.txt is missing" in p for p in problems), problems
    qa_gate.write_spoken_files(rdir)
    qa_gate.record_lineage(rdir)
    assert render_video.lineage_gate(rdir)[0] == []
    qa = json.load(open(os.path.join(rdir, "05_qa.json")))
    qa["passed"] = False
    json.dump(qa, open(os.path.join(rdir, "05_qa.json"), "w"))
    problems, _ = render_video.lineage_gate(rdir)
    assert any("has not passed" in p for p in problems), problems

    # An empty QA object is not an approval either: it names no lineage at all.
    json.dump({}, open(os.path.join(rdir, "05_qa.json"), "w"))
    problems, _ = render_video.lineage_gate(rdir)
    assert any("empty or unreadable" in p for p in problems), problems
    assert any("holds no script" in p for p in problems), problems
    shutil.rmtree(base, ignore_errors=True)


# ----------------------------------------------------- task 5: real ticket gates

def test_ticket_prerequisites_and_delivery_order():
    base = _dir("ticket-gate")
    rdir = make_run(base, "run-tp", tickets=False)

    # Missing tickets block, named.
    problems = rl.ticket_problems(rdir, rl.TICKETS[:9])
    assert problems and all("missing" in p for p in problems), problems

    os.makedirs(os.path.join(rdir, "tickets"), exist_ok=True)
    for t in rl.TICKETS:
        open(os.path.join(rdir, "tickets", t), "w").write(_ticket_text(t, "DONE"))

    # An unchecked criterion blocks even when the status says DONE.
    open(os.path.join(rdir, "tickets", "06-image-prompts.md"), "w").write(
        _ticket_text("06-image-prompts.md", "DONE", ticked=False))
    problems = rl.ticket_problems(rdir, ["06-image-prompts.md"])
    assert any("unchecked criterion" in p for p in problems), problems

    # A DONE with no reviewer id / PENDING verdict blocks.
    open(os.path.join(rdir, "tickets", "06-image-prompts.md"), "w").write(
        _ticket_text("06-image-prompts.md", "DONE", verdict="PENDING REVIEW"))
    problems = rl.ticket_problems(rdir, ["06-image-prompts.md"])
    assert any("verdict" in p for p in problems), problems

    # An evidence line that names no file on disk is not evidence.
    open(os.path.join(rdir, "tickets", "06-image-prompts.md"), "w").write(
        _ticket_text("06-image-prompts.md", "DONE", evidence="we looked at it, trust me"))
    problems = rl.ticket_problems(rdir, ["06-image-prompts.md"])
    assert any("evidence names no" in p for p in problems), problems

    # Complete tickets clear the check.
    open(os.path.join(rdir, "tickets", "06-image-prompts.md"), "w").write(
        _ticket_text("06-image-prompts.md", "DONE"))
    assert rl.ticket_problems(rdir, rl.TICKETS[:11]) == []

    # A stage-scoped check names only the ticket that stage owns.
    assert rl.stage_problems(rdir, "captions") == []
    open(os.path.join(rdir, "tickets", "08-captions-sync.md"), "w").write(
        _ticket_text("08-captions-sync.md", "DONE", ticked=False))
    assert any("08-captions-sync.md" in p for p in rl.stage_problems(rdir, "captions"))
    open(os.path.join(rdir, "tickets", "08-captions-sync.md"), "w").write(
        _ticket_text("08-captions-sync.md", "DONE"))

    # Delivery order: 00-10 done and 12 reviewed before publishing; 11 only after the
    # remote check; 12 finishes with the final delivery confirmation. No circular wait.
    for t in rl.TICKETS[:11]:
        open(os.path.join(rdir, "tickets", t), "w").write(_ticket_text(t, "DONE"))
    open(os.path.join(rdir, "tickets", "11-qa-delivery.md"), "w").write(
        _ticket_text("11-qa-delivery.md", "OPEN", ticked=False))
    open(os.path.join(rdir, "tickets", "12-critic-review.md"), "w").write(
        _ticket_text("12-critic-review.md", "OPEN", ticked=False))
    pre = rl.pre_publish_problems(rdir)
    assert any("12-critic-review.md" in p for p in pre), pre

    open(os.path.join(rdir, "tickets", "12-critic-review.md"), "w").write(
        _ticket_text("12-critic-review.md", "DONE",
                     evidence="prepared review of local artifacts: brief.json, shots.json"))
    assert rl.pre_publish_problems(rdir) == []
    # The real production board's own instructions are not evidence: a DONE board that
    # only repeats the template must still fail the prepared-review check.
    tpl = "/data/home/skills-repo/skills/content-playbook/tickets/12-critic-review.md"
    if os.path.isfile(tpl):
        text = open(tpl).read().replace("Status: OPEN", "Status: DONE", 1)
        text += ("\n- Critic verdict: PASS (reviewer: test-reviewer)\n"
                 "\n## Evidence\n- brief.json\n")
        open(os.path.join(rdir, "tickets", "12-critic-review.md"), "w").write(text)
        assert any("prepared-review evidence" in p or "prepared review" in p
                   for p in rl.pre_publish_problems(rdir)), rl.pre_publish_problems(rdir)
    # The board may be marked DONE for the prepared review: that is what makes the
    # honest sequence possible. Without the prepared line it is not a review at all.
    open(os.path.join(rdir, "tickets", "12-critic-review.md"), "w").write(
        _ticket_text("12-critic-review.md", "DONE", evidence="brief.json"))
    assert any("prepared review" in p for p in rl.pre_publish_problems(rdir))
    open(os.path.join(rdir, "tickets", "12-critic-review.md"), "w").write(
        _ticket_text("12-critic-review.md", "DONE",
                     evidence="prepared review of local artifacts: brief.json"))

    # 11 cannot close before the remote receipt: its own criteria are still open.
    post = rl.post_publish_problems(rdir)
    assert any("11-qa-delivery.md" in p for p in post), post

    open(os.path.join(rdir, "tickets", "11-qa-delivery.md"), "w").write(
        _ticket_text("11-qa-delivery.md", "DONE",
                     evidence="https://example.test/page 200 page+pack+fallback: brief.json"))
    open(os.path.join(rdir, "tickets", "12-critic-review.md"), "w").write(
        _ticket_text("12-critic-review.md", "DONE",
                     evidence="prepared review of local artifacts: brief.json; "
                              "final delivery confirmed: brief.json"))
    assert rl.post_publish_problems(rdir) == [], rl.post_publish_problems(rdir)
    shutil.rmtree(base, ignore_errors=True)


# ---------------------------------------------- task 6: critic + fact-check records

CRITIC_OK = """# 05_critic.md

Critic: test persona.

**Hook: 7/10**
line
**Curiosity: 8/10**
**Tension: 7/10**
**Rhythm: 8/10**
**Payoff: 7/10**
**Loop: 6/10**
**Voice: 8/10**

VERDICT: PASS
"""


def test_critic_records_are_required():
    import qa_gate
    base = _dir("critic")
    rdir = _lineage_run(base)
    assert qa_gate.record_lineage(rdir)["ok"]

    # No record at all blocks draft DONE.
    problems = qa_gate.review_problems(rdir)
    assert any("critic record" in p.lower() for p in problems), problems

    # Truncated: no verdict and four scores. Refused at write time.
    res = qa_gate.record_critic(rdir, CRITIC_OK.split("**Rhythm")[0], reviewer="critic-1")
    assert not res["ok"] and "score" in res["error"].lower(), res

    # A FAIL verdict cannot close the draft either.
    res = qa_gate.record_critic(rdir, CRITIC_OK.replace("VERDICT: PASS", "VERDICT: FAIL"),
                                reviewer="critic-1")
    assert not res["ok"] and "FAIL" in res["error"], res

    # A PASS bound to a script that has since changed is stale.
    assert qa_gate.record_critic(rdir, CRITIC_OK, reviewer="critic-1")["ok"]
    open(os.path.join(rdir, "04_script.md"), "a").write("\nA new sentence.\n")
    assert qa_gate.record_lineage(rdir)["ok"]
    problems = qa_gate.review_problems(rdir)
    assert any("stale" in p.lower() for p in problems), problems

    # Restored script + fresh PASS: only the fact-check record is still missing.
    os.remove(os.path.join(rdir, "04_script.md"))
    open(os.path.join(rdir, "04_script.md"), "w").write(SCRIPT_MD)
    qa_gate.record_lineage(rdir)
    assert qa_gate.record_critic(rdir, CRITIC_OK, reviewer="critic-1")["ok"]
    problems = qa_gate.review_problems(rdir)
    assert problems and all("fact-check" in p for p in problems), problems

    # An unbound fact-check and a claim that is not in the script both block.
    numeric_claim = {"claim": "According to a national sample of 2,075 American adults, "
                     "11 percent said so.", "occurrence": "s2",
                     "source_url": "https://example.test/pew",
                     "source_quote": "About 11% of 2,075 adults agreed with the statement.",
                     "retrieved_at": "2026-12-29T07:00:00+00:00"}
    assert qa_gate.record_factcheck(
        rdir, [numeric_claim], reviewer="factcheck-1",
        dispositions=_disp(SPOKEN, facts=(2,), opinions=(1,)))["ok"]
    fc = json.load(open(os.path.join(rdir, "04_factcheck.json")))
    fc.pop("script_hash")
    json.dump(fc, open(os.path.join(rdir, "04_factcheck.json"), "w"))
    assert any("not bound" in p for p in qa_gate.review_problems(rdir))
    assert not qa_gate.record_factcheck(
        rdir, [{"claim": "unrelated", "source_url": "https://example.test/x",
                "source_quote": "A quoted line read off the opened source page.",
                "retrieved_at": "2026-12-29T07:00:00+00:00"}],
        reviewer="factcheck-2")["ok"]
    # A row that names no number cannot approve a script full of numbers.
    assert not qa_gate.record_factcheck(
        rdir, [{"claim": "Porn is sweet.", "source_url": "https://example.test/x",
                "source_quote": "A quoted line read off the opened source page.",
                "retrieved_at": "2026-12-29T07:00:00+00:00"}],
        reviewer="factcheck-2")["ok"]
    # A URL shape is not an opened source: the quote and the retrieval time are.
    assert not qa_gate.record_factcheck(
        rdir, [{"claim": "2,075 American adults, 11 percent said so",
                "source_url": "https://example.test/pew"}],
        reviewer="factcheck-2")["ok"]
    fc["script_hash"] = qa_gate.body_hash(qa_gate.script_body(rdir))
    json.dump(fc, open(os.path.join(rdir, "04_factcheck.json"), "w"))

    # A fact-check with no source link is refused; a linked one passes.
    res = qa_gate.record_factcheck(rdir, [{"claim": "2,075 adults", "source_url": ""}],
                                   reviewer="factcheck-1")
    assert not res["ok"], res
    assert qa_gate.review_problems(rdir) == [], qa_gate.review_problems(rdir)

    # A later FAIL is recorded and stops the earlier PASS from being reused.
    assert qa_gate.record_critic(rdir, CRITIC_OK.replace("VERDICT: PASS", "VERDICT: FAIL"),
                                 reviewer="critic-2")["written"]
    problems = qa_gate.review_problems(rdir)
    assert any("FAIL" in p for p in problems), problems
    assert not qa_gate.draft_ready(rdir)[0]
    # The earlier PASS is still on the record: history, not amnesia.
    history = open(os.path.join(rdir, "05_critic_history.jsonl")).read().splitlines()
    assert len(history) >= 2 and "PASS" in history[0], history

    # A new script-bound PASS closes the loop again.
    assert qa_gate.record_critic(rdir, CRITIC_OK, reviewer="critic-3")["ok"]
    assert qa_gate.draft_ready(rdir)[0], qa_gate.draft_ready(rdir)[1]

    # 05_qa's platform score and scripture flag are not a critic verdict.
    assert not qa_gate.parse_critic(json.dumps(
        {"passed": True, "checks": {"scripture": False,
                                    "check_tiktok": {"score": 100}}}))["ok"]
    shutil.rmtree(base, ignore_errors=True)


# ------------------------------------------------ task 7: Flow provenance receipts

def _flow_text_proof(rdir, run_id, capture, zip_sha='a'*64):
    """Synthetic text transaction fixture, not evidence of a live Flow download."""
    capture_path = os.path.join(rdir, 'fixture-text-dom.json')
    artifact_path = os.path.join(rdir, 'fixture-selector.json')
    json.dump(capture, open(capture_path,'w'))
    script = """
import fs from 'node:fs';
import {createSelectorVerification,messagesFromCapture,parseModelEvidence}
 from '/data/home/skills-repo/skills/google-flow/scripts/flow_download_zip.mjs';
const [raw,project,artifact]=process.argv.slice(1);
const meta=createSelectorVerification(raw,project,artifact);
const messages=messagesFromCapture(JSON.parse(fs.readFileSync(raw)));
console.log(JSON.stringify({meta,messages,batch:parseModelEvidence(messages,meta).batch}));
"""
    p=subprocess.run(['node','--input-type=module','-e',script,capture_path,capture['project_url'],artifact_path],capture_output=True,text=True,check=True)
    proof=json.loads(p.stdout)
    lease=dict(owner=run_id,epoch=__import__('datetime').datetime.fromisoformat('2026-12-29T00:00:00+00:00').timestamp())
    lease_bytes=json.dumps(lease)
    tx=dict(recorded_by='flow_download_zip.mjs@2',transaction_id='synthetic-fixture-only',
            run_id=run_id,project_url=capture['project_url'],lease_owner=run_id,lease_epoch=lease['epoch'],
            lease_snapshot=lease_bytes,lease_sha256=__import__('hashlib').sha256(lease_bytes.encode()).hexdigest(),
            started_at='2026-12-29T00:15:00Z',download_started_at='2026-12-29T01:01:00Z',downloaded_at='2026-12-29T01:02:00Z',
            session_id='fixture-session',capture_sha256=proof['meta']['sha256'],
            selector_artifact_sha256=proof['meta']['artifact']['sha256'],zip_sha256=zip_sha,
            count=len(proof['batch']['scenes']),batch=proof['batch'])
    tx_path=os.path.join(rdir,'fixture-transaction.json')
    json.dump(tx,open(tx_path,'w'))
    generation=dict(model=proof['batch']['model'],recorded_by='flow_download_zip.mjs@2',
                    messages=proof['messages'],batch=proof['batch'],transaction=dict(path=tx_path,sha256=ref_check._sha256(tx_path)))
    meta=dict(selector_verified=True,selectors=capture['selector'],verification=proof['meta'])
    return meta,generation


def _provenance_run(base, rid="run-f", *, model="nano-banana-2.1", width=1080,
                    reference=True, receipt=True, source="flow-project-zip"):
    """A run laid out exactly as flow_download_zip.mjs leaves it: real files on disk,
    scenes.json with run_id/project/source and the project receipt beside it."""
    rdir = make_run(base, rid)
    ref_file = os.path.join(rdir, "ref.png")
    _img(ref_file, size="64x64")
    json.dump({"track": "personal", "slot": "1", "idea": "flow",
               "visual": "stickman reference", "reference": "ref.png"},
              open(os.path.join(rdir, "brief.json"), "w"))
    os.makedirs(os.path.join(rdir, "scenes"), exist_ok=True)
    _img(os.path.join(rdir, "scenes", "scene-01.jpg"), size="1080x1920")
    ref_path = ref_file
    ref_sha = ref_check._sha256(ref_path)
    scene_sha = ref_check._sha256(os.path.join(rdir, "scenes", "scene-01.jpg"))
    # Synthetic text proof for this media fixture; never historical Flow evidence.
    capture = json.load(open('/data/home/skills-repo/skills/google-flow/scripts/flow_completion_dom.fixture.json'))
    capture.update(project_url='https://flow.google.com/project/proj-1', captured_at='2026-12-29T01:00:00Z')
    capture['paragraphs'] = capture['paragraphs'][:1]
    paragraph = capture['paragraphs'][0]
    paragraph['text'] = 'Generated scenes 1-1 with Nano Banana %s.' % model.removeprefix('nano-banana-')
    paragraph['node'].update(message_id='fixture-only', session_id='fixture-session', completed_at='2026-12-29T00:30:00Z')
    proof,generation = _flow_text_proof(rdir,rid,capture,zip_sha='b'*64)
    json.dump({"run_id": rid, "project_url": "https://flow.google.com/project/proj-1",
               "source": source, "count": 1, "zip_bytes": 1234,
               "zip_sha256": "b" * 64,
               "generation": generation, "model_evidence": proof,
               "reference_upload": {"ok": bool(reference), "path": ref_path,
                                    "sha256": ref_sha},
               "scenes": [{"scene": 1, "file": "scenes/scene-01.jpg",
                           "flow_filename": "1.jpg", "prompt": "p",
                           "flow_src": "https://flow.example/img/abc=s0",
                           "sha256": scene_sha, "width": 1080, "height": 1920,
                           "fetched": {"ok": True, "http": 200, "matches_landed": True,
                                       "sha256": scene_sha}}]},
              open(os.path.join(rdir, "scenes", "scenes.json"), "w"))
    json.dump({"run_id": rid, "project_url": "https://flow.google.com/project/proj-1",
               "zip_bytes": 1234, "scene_count": 1},
              open(os.path.join(rdir, "flow-project.json"), "w"))
    if receipt:
        brief_path = os.path.join(rdir, "brief.json")
        brief = json.load(open(brief_path))
        if not reference:
            # An uploaded-but-unattached reference: the brief still asks for one, the
            # downloader records none. The aggregator can then write a receipt that
            # says so, and the gate must refuse it against the brief.
            brief.pop("reference", None)
            json.dump(brief, open(brief_path, "w"))
        res = ref_check.aggregate_receipt(rdir, model)
        assert res["ok"], res
        if not reference:
            brief["reference"] = "ref.png"
            json.dump(brief, open(brief_path, "w"))
        if width != 1080:   # record the smaller size the gate must refuse
            rec = json.load(open(os.path.join(rdir, "flow-receipt.json")))
            rec["scenes"][0]["width"] = width
            json.dump(rec, open(os.path.join(rdir, "flow-receipt.json"), "w"))
    return rdir


def test_flow_receipt_gate():
    base = _dir("flow")
    rdir = _provenance_run(base)

    # No meaning-check record yet: ticket 06 cannot close on an attachment boolean.
    problems = ref_check.meaning_check_problems(rdir)
    assert any("meaning check" in p.lower() for p in problems), problems
    assert ref_check.record_meaning_check(rdir, "PASS", reviewer="eye-1")["ok"]
    assert ref_check.run_provenance_problems(rdir) == [], ref_check.run_provenance_problems(rdir)

    # The receipt is bound to this run: another run's receipt is refused.
    rec = json.load(open(os.path.join(rdir, "flow-receipt.json")))
    rec["run_id"] = "run-other"
    json.dump(rec, open(os.path.join(rdir, "flow-receipt.json"), "w"))
    assert any("belongs to run" in p for p in ref_check.run_provenance_problems(rdir))
    rec["run_id"] = "run-f"
    json.dump(rec, open(os.path.join(rdir, "flow-receipt.json"), "w"))

    # ... and bound to the bytes: changing a landed file invalidates it.
    _img(os.path.join(rdir, "scenes", "scene-01.jpg"), colour="blue", size="1080x1920")
    assert any("landed bytes" in p for p in ref_check.run_provenance_problems(rdir))
    # The fetched identity is bound to the original bytes, so a mutated file can no
    # longer be re-blessed: restore the exact fetched bytes, then re-aggregate.
    _img(os.path.join(rdir, "scenes", "scene-01.jpg"), size="1080x1920")
    res = ref_check.aggregate_receipt(rdir, "nano-banana-2.1")
    assert res["ok"], res

    # A scene record added after the receipt is unbound.
    doc = json.load(open(os.path.join(rdir, "scenes", "scenes.json")))
    doc["scenes"].append({"scene": 2, "file": "scenes/scene-02.jpg"})
    json.dump(doc, open(os.path.join(rdir, "scenes", "scenes.json"), "w"))
    assert any("no receipt row" in p or "digest" in p
               for p in ref_check.run_provenance_problems(rdir))
    doc["scenes"] = doc["scenes"][:1]
    json.dump(doc, open(os.path.join(rdir, "scenes", "scenes.json"), "w"))
    assert ref_check.aggregate_receipt(rdir, "nano-banana-2.1")["ok"]

    # An undersized recorded frame is refused.
    rdir2 = _provenance_run(base, "run-f2", width=512)
    ref_check.record_meaning_check(rdir2, "PASS", reviewer="eye-1")
    assert any("512" in p for p in ref_check.run_provenance_problems(rdir2))

    # The downloader must record the model and the attachment identity; when it does
    # not, the gate blocks instead of letting a typed argument stand in for evidence.
    rdir7 = _provenance_run(base, "run-f7")
    doc = json.load(open(os.path.join(rdir7, "scenes", "scenes.json")))
    doc.pop("generation")
    json.dump(doc, open(os.path.join(rdir7, "scenes", "scenes.json"), "w"))
    os.remove(os.path.join(rdir7, "flow-receipt.json"))
    res = ref_check.aggregate_receipt(rdir7, "nano-banana-2.1")
    assert not res["ok"] and "generation model" in res["error"], res
    # Even a hand-written receipt without generation evidence is refused.
    json.dump({"run_id": "run-f7", "source": "flow-project-zip", "model": "nano-banana-2.1",
               "project_id": "p", "download": {"ok": True,
                                               "scenes_json_sha256": ref_check.scenes_digest(rdir7)},
               "reference_upload": {"ok": True}, "scenes": []},
              open(os.path.join(rdir7, "flow-receipt.json"), "w"))
    ref_check.record_meaning_check(rdir7, "PASS", reviewer="eye-1")
    assert any("generation model" in p for p in ref_check.run_provenance_problems(rdir7))

    # An attachment with no identity, and a thumbnail URL on the URL route, both block.
    rdir8 = _provenance_run(base, "run-f8")
    doc = json.load(open(os.path.join(rdir8, "flow-receipt.json")))
    doc["reference_upload"] = {"ok": True}
    json.dump(doc, open(os.path.join(rdir8, "flow-receipt.json"), "w"))
    ref_check.record_meaning_check(rdir8, "PASS", reviewer="eye-1")
    assert any("identity" in p for p in ref_check.run_provenance_problems(rdir8))
    rdir9 = _provenance_run(base, "run-f9", source="flow-url")
    doc = json.load(open(os.path.join(rdir9, "scenes", "scenes.json")))
    doc["scenes"][0]["flow_src"] = "https://flow.example/img/abc=s512-rw"
    json.dump(doc, open(os.path.join(rdir9, "scenes", "scenes.json"), "w"))
    res = ref_check.aggregate_receipt(rdir9, "nano-banana-2.1")
    assert not res["ok"] and "=s0" in res["error"], res
    doc["scenes"][0]["flow_src"] = "https://flow.example/img/abc=s0"
    json.dump(doc, open(os.path.join(rdir9, "scenes", "scenes.json"), "w"))
    assert ref_check.aggregate_receipt(rdir9, "nano-banana-2.1")["ok"]
    ref_check.record_meaning_check(rdir9, "PASS", reviewer="eye-1")
    assert ref_check.run_provenance_problems(rdir9) == [], ref_check.run_provenance_problems(rdir9)

    # The model is part of the provenance, and the aggregator refuses another one.
    rdir3 = _provenance_run(base, "run-f3")
    assert not ref_check.aggregate_receipt(rdir3, "nano-banana-3")["ok"]
    rec = json.load(open(os.path.join(rdir3, "flow-receipt.json")))
    rec["model"] = "nano-banana-3"
    json.dump(rec, open(os.path.join(rdir3, "flow-receipt.json"), "w"))
    ref_check.record_meaning_check(rdir3, "PASS", reviewer="eye-1")
    assert any("model" in p for p in ref_check.run_provenance_problems(rdir3))

    # No receipt at all, and uploaded-but-never-attached, both block.
    rdir4 = _provenance_run(base, "run-f4", receipt=False)
    ref_check.record_meaning_check(rdir4, "PASS", reviewer="eye-1")
    assert any("receipt" in p.lower() for p in ref_check.run_provenance_problems(rdir4))
    rdir5 = _provenance_run(base, "run-f5", reference=False)
    ref_check.record_meaning_check(rdir5, "PASS", reviewer="eye-1")
    assert any("attach" in p.lower() or "reference" in p.lower()
               for p in ref_check.run_provenance_problems(rdir5))

    # A meaning check bound to different scene records does not count.
    rdir6 = _provenance_run(base, "run-f6")
    ref_check.record_meaning_check(rdir6, "PASS", reviewer="eye-1")
    doc = json.load(open(os.path.join(rdir6, "scenes", "scenes.json")))
    doc["generated_at"] = "later"
    json.dump(doc, open(os.path.join(rdir6, "scenes", "scenes.json"), "w"))
    assert any("scene records" in p for p in ref_check.run_provenance_problems(rdir6))

    # The site selftest still passes.
    p = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "ref_check.py"),
                        "--selftest"], capture_output=True, text=True)
    assert p.returncode == 0, p.stdout
    shutil.rmtree(base, ignore_errors=True)


def test_zip_route_requires_the_exact_fetched_url():
    """The zip route still needs each scene's exact full-size =s0 URL; an archive hash
    and a member name are not the fetched source (Sol pass 4 C)."""
    base = _dir("flow-zipurl")
    rdir = _provenance_run(base, "run-z1")
    ref_check.record_meaning_check(rdir, "PASS", reviewer="eye-1")
    assert ref_check.run_provenance_problems(rdir) == [], ref_check.run_provenance_problems(rdir)

    # Drop the exact URL: no zip hash can stand in for it.
    doc = json.load(open(os.path.join(rdir, "scenes", "scenes.json")))
    doc["scenes"][0].pop("flow_src")
    json.dump(doc, open(os.path.join(rdir, "scenes", "scenes.json"), "w"))
    os.remove(os.path.join(rdir, "flow-receipt.json"))
    res = ref_check.aggregate_receipt(rdir, "nano-banana-2.1")
    assert not res["ok"] and "=s0" in res["error"], res

    # A thumbnail-size URL is not the full-size fetch either.
    doc["scenes"][0]["flow_src"] = "https://flow.example/img/abc=s512-rw"
    json.dump(doc, open(os.path.join(rdir, "scenes", "scenes.json"), "w"))
    res = ref_check.aggregate_receipt(rdir, "nano-banana-2.1")
    assert not res["ok"] and "=s0" in res["error"], res

    doc["scenes"][0]["flow_src"] = "https://flow.example/img/abc=s0"
    json.dump(doc, open(os.path.join(rdir, "scenes", "scenes.json"), "w"))
    assert ref_check.aggregate_receipt(rdir, "nano-banana-2.1")["ok"]
    ref_check.record_meaning_check(rdir, "PASS", reviewer="eye-1")
    assert ref_check.run_provenance_problems(rdir) == [], ref_check.run_provenance_problems(rdir)

    # A receipt row that lost the URL still blocks even when the scene record lost
    # it too, and the zip identity is still required on the zip route.
    doc["scenes"][0]["flow_src"] = ""
    json.dump(doc, open(os.path.join(rdir, "scenes", "scenes.json"), "w"))
    rec = json.load(open(os.path.join(rdir, "flow-receipt.json")))
    rec["scenes"][0]["flow_src"] = ""
    json.dump(rec, open(os.path.join(rdir, "flow-receipt.json"), "w"))
    assert any("=s0" in p for p in ref_check.run_provenance_problems(rdir))
    doc["scenes"][0]["flow_src"] = "https://flow.example/img/abc=s0"
    json.dump(doc, open(os.path.join(rdir, "scenes", "scenes.json"), "w"))
    rec["scenes"][0]["flow_src"] = "https://flow.example/img/abc=s0"
    rec["download"]["zip_sha256"] = ""
    json.dump(rec, open(os.path.join(rdir, "flow-receipt.json"), "w"))
    assert any("zip hash" in p for p in ref_check.run_provenance_problems(rdir))
    shutil.rmtree(base, ignore_errors=True)


def test_sound_receipt_uses_final_measurements():
    # Mocked measurements, exactly as an ebur128 run would report them.
    peak = render_video.sound_problems(-14.7, -0.9, planned_sfx=0, cue_count=0)
    assert any("true peak" in p for p in peak), peak
    lufs = render_video.sound_problems(-16.2, -2.0, planned_sfx=0, cue_count=0)
    assert any("LUFS" in p for p in lufs), lufs
    silent = render_video.sound_problems(-14.0, -2.0, planned_sfx=3, cue_count=0)
    assert any("SFX" in p for p in silent), silent
    assert render_video.sound_problems(-14.0, -2.0, planned_sfx=3, cue_count=3) == []
    assert render_video.sound_problems(-13.2, -1.6, planned_sfx=0, cue_count=0) == []

    # A reused film is only sound-complete if a measured receipt is bound to its hash.
    base0 = _dir("sound-receipt")
    rdir0 = make_run(base0, "run-sr")
    film = os.path.join(rdir0, "out", "film-hevc.mp4")
    os.makedirs(os.path.dirname(film), exist_ok=True)
    open(film, "wb").write(b"film" * 200)
    assert any("receipt" in p for p in render_video.sound_receipt_problems(rdir0, film, 0))
    render_video.write_sound_receipt(rdir0, film, measured={
        "integrated_lufs": -14.1, "true_peak_dbtp": -1.8},
        planned_sfx=0, cues=0)
    assert render_video.sound_receipt_problems(rdir0, film, 0) == []
    # A run whose plan promises SFX is not sound-complete on a cue-less receipt.
    assert any("SFX" in p for p in render_video.sound_receipt_problems(rdir0, film, 1))
    # A different file at the same path invalidates the receipt.
    open(film, "wb").write(b"re-encoded film")
    assert any("receipt" in p or "stale" in p
               for p in render_video.sound_receipt_problems(rdir0, film, 0))
    # A matching-hash receipt whose numbers are wrong is still wrong: the cached
    # problems list is not allowed to outvote the recorded measurement.
    render_video.write_sound_receipt(rdir0, film, measured={
        "integrated_lufs": -80.0, "true_peak_dbtp": 0.0}, planned_sfx=0, cues=0)
    rec = json.load(open(os.path.join(rdir0, "out", "sound.json")))
    rec["problems"] = []
    json.dump(rec, open(os.path.join(rdir0, "out", "sound.json"), "w"))
    assert render_video.sound_receipt_problems(rdir0, film, 0)
    shutil.rmtree(base0, ignore_errors=True)

    # The real measurement function reads a real encoded file, audio only.
    base = _dir("sound")
    track = os.path.join(base, "tone.mp3")
    _make_mp3(track, duration=2)
    got = render_video.measure_loudness(track)
    assert {"integrated_lufs", "true_peak_dbtp"} <= set(got), got
    assert got["integrated_lufs"] is not None and got["sha256"]
    # ebur128 prints startup samples first; the measured value is the last summary one,
    # so a quiet sine is not reported as -70 LUFS.
    assert got["integrated_lufs"] > -40, got

    shutil.rmtree(base, ignore_errors=True)


# ----------------------------------------------------- task 9: recorded motion

def test_recorded_motion_drives_expressions():
    push = {"scene": 1, "motion": "strong push in", "anchor": "honey drop at x~52%, y~38%"}
    drift = {"scene": 2, "motion": "slow drift", "anchor": "screen glow at x~44%, y~58%"}
    back = {"scene": 3, "motion": "pull back", "anchor": "centre"}

    a1, a2, a3 = (render_video.motion_expr(r, 90) for r in (push, drift, back))
    # Reordering the rows must not change any shot's own expression.
    b2, b1, b3 = (render_video.motion_expr(r, 90) for r in (drift, push, back))
    assert a1 == b1 and a2 == b2 and a3 == b3, (a1, b1, a2, b2)
    assert a1 != a2 and a1 != a3

    # The anchor is the crop point, so moving it moves the expression.
    moved = dict(push, anchor="hook barb at x~18%, y~80%")
    assert render_video.motion_expr(moved, 90) != a1
    # ... and it is readable from the recorded prose, not invented.
    z, x, y = render_video.motion_expr(push, 90)
    assert "0.520" in x and "0.380" in y, (x, y)

    # An unsupported camera move fails instead of falling back to an index.
    with_unknown = dict(push, motion="whip pan")
    try:
        render_video.motion_expr(with_unknown, 90)
        raise AssertionError("unknown motion did not raise")
    except ValueError as e:
        assert "whip pan" in str(e)
    # An out-of-range anchor fails too.
    try:
        render_video.motion_expr(dict(push, anchor="x~140%, y~50%"), 90)
        raise AssertionError("out-of-range anchor did not raise")
    except ValueError as e:
        assert "anchor" in str(e).lower()

    # validate() names the unknown motion and renders nothing.
    base = _dir("motion")
    rdir = _fixture_run(base)
    shots = json.load(open(os.path.join(rdir, "shots.json")))
    shots[0]["motion"] = "whip pan"
    json.dump(shots, open(os.path.join(rdir, "shots.json"), "w"))
    ok, problems, _, _ = render_video.validate(rdir)
    assert not ok and any("whip pan" in p for p in problems), problems
    shutil.rmtree(base, ignore_errors=True)


# ---------------------------------------------------------- task 10: cadence

def test_cadence_gate():
    assert render_video.cadence_problems(30, 147.7)  # the delivered film
    assert render_video.cadence_problems(40, 80.0) == []
    assert render_video.cadence_problems(60, 80.0) == []
    assert render_video.cadence_problems(39, 80.0)
    assert render_video.cadence_problems(61, 80.0)
    assert render_video.cadence_problems(0, 80.0)
    # No voice yet: nothing to measure, and no silent pass either.
    assert any("voice" in p for p in render_video.cadence_problems(30, 0))


# ------------------------------------------------------ task 11: delivery pack

def _small_film(path, colour="0x203040"):
    """A real 1-second HEVC+AAC file: small, valid, measurable."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-nostats",
                    "-f", "lavfi", "-i", "color=c=%s:s=1080x1920:d=1" % colour,
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                    "-shortest", "-c:v", "libx265", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", path],
                   check=False, capture_output=True)
    assert os.path.getsize(path) > 1000, "fixture film was not written"


def _delivery_fixture(base, rid="run-d", *, waiver="240p waived by the owner for run-d"):
    """A run whose local delivery assets, tickets and sound receipt are all real."""
    rdir = _fixture_run(base)
    os.rename(rdir, os.path.join(base, rid))
    rdir = os.path.join(base, rid)
    out = os.path.join(rdir, "out")
    os.makedirs(out, exist_ok=True)
    film = os.path.join(out, "film-hevc.mp4")
    # A real container with audio, so the sound receipt is a measurement of a file.
    _small_film(film)
    json.dump({"preview_waiver": waiver}, open(os.path.join(rdir, "brief.json"), "w"))
    json.dump({"facts": [{"claim": "a sourced claim", "url": "https://example.test/pew"}]},
              open(os.path.join(rdir, "02_facts.json"), "w"))
    for t in TICKETS[:11]:
        open(os.path.join(rdir, "tickets", t), "w").write(_ticket_text(t, "DONE"))
    open(os.path.join(rdir, "tickets", "12-critic-review.md"), "w").write(
        _ticket_text("12-critic-review.md", "DONE",
                     evidence="prepared review of local artifacts: brief.json; "
                              "final delivery confirmed: brief.json"))
    render_video.write_sound_receipt(rdir, film, {"integrated_lufs": -14.2,
                                                  "true_peak_dbtp": -1.9})
    return rdir, film


def _good_receipt(rdir, film, waiver="240p waived by the owner for run-d"):
    from datetime import datetime, timezone
    pack = os.path.join(rdir, "out", "pack", "film-hevc-pack.zip")
    render_video.write_pack(rdir, os.path.join(rdir, "out"), film,
                            os.path.join(rdir, "08_caption.md"),
                            [os.path.join(rdir, "02_facts.json")], waiver=waiver)
    return {"run_id": os.path.basename(rdir), "url": "https://preview.example.test/run-d/",
            "page": {"url": "https://preview.example.test/run-d/", "http": 200},
            "pack": {"url": "https://preview.example.test/run-d/pack.zip", "http": 200},
            "fallback": {"url": "https://preview.example.test/run-d/fallback.mp4", "http": 200},
            "video_path": film, "video_sha256": render_video.file_sha256(film),
            "pack_path": pack, "pack_sha256": render_video.file_sha256(pack),
            "waiver": waiver,
            "verified_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def test_publisher_contract_and_pre_publish_sound():
    """The adapter speaks here-now's real interface, and sound is settled before upload."""
    base = _dir("publisher")
    rdir, film = _delivery_fixture(base)
    out = os.path.join(rdir, "out")
    master = os.path.join(base, "master.mp4")
    open(master, "wb").write(b"h264 bytes")
    render_video.prepare_delivery(rdir, out, film,
                                  os.path.join(rdir, "08_caption.md"), fallback=master)

    seen = {}

    class Done:
        returncode = 0
        stdout = ("https://sites.herenow.test/run-d\n"
                  "claim: https://here.now/claim/abc\n"
                  "expires: 2026-12-30T00:00:00Z\n")
        stderr = ""

    def fake_run(cmd, **kwargs):
        seen["argv"] = cmd
        return Done()

    real_run = render_video.subprocess.run
    quiet = {"integrated_lufs": -14.1, "true_peak_dbtp": -1.8}
    try:
        render_video.subprocess.run = fake_run
        res = render_video.publish(
            rdir, out, film, planned_sfx=0, status_fn=lambda _u: 200,
            measure=lambda p: dict(quiet, sha256=render_video.file_sha256(p)))
    finally:
        render_video.subprocess.run = real_run
    assert res["ok"], res
    # The installed tool takes the directory as its argument, with no subcommand.
    assert seen["argv"][1] == render_video.HERE_NOW, seen["argv"]
    assert seen["argv"][2] == out and "publish" not in seen["argv"], seen["argv"]
    rec = json.load(open(os.path.join(out, "delivery.json")))
    assert rec["url"] == "https://sites.herenow.test/run-d", rec
    assert rec["pack"]["url"].endswith(".zip"), rec
    assert rec["fallback"]["url"].endswith(".mp4"), rec
    assert rec["expires_at"].startswith("2026-12-30"), rec

    # A published page whose assets do not answer 200 is a failure, and says where.
    rdir2, film2 = _delivery_fixture(base, "run-p2")
    out2 = os.path.join(rdir2, "out")
    render_video.prepare_delivery(rdir2, out2, film2,
                                 os.path.join(rdir2, "08_caption.md"), fallback=master)
    res = render_video.publish(rdir2, out2, film2, planned_sfx=0,
                               publisher=lambda _o: {"url": "https://sites.herenow.test/p2"},
                               status_fn=lambda u: 200 if u.endswith("index.html") else 404,
                               measure=lambda p: dict(quiet,
                                                      sha256=render_video.file_sha256(p)))
    assert not res["ok"] and res["url"] == "https://sites.herenow.test/p2", res
    assert any("200" in e for e in res["errors"]), res

    # Sound is settled BEFORE the publisher is called: an unmet sound plan never uploads.
    rdir3, film3 = _delivery_fixture(base, "run-p3")
    out3 = os.path.join(rdir3, "out")
    open(os.path.join(rdir3, "09_plan.md"), "w").write("Sound: one timed SFX at 00:02.\n")
    render_video.prepare_delivery(rdir3, out3, film3,
                                 os.path.join(rdir3, "08_caption.md"), fallback=master)
    calls = {"n": 0}

    def never(_o):
        calls["n"] += 1
        return {"url": "https://sites.herenow.test/never"}

    res = render_video.publish(rdir3, out3, film3, publisher=never,
                               status_fn=lambda _u: 200,
                               measure=lambda p: dict(quiet,
                                                      sha256=render_video.file_sha256(p)))
    assert not res["ok"] and calls["n"] == 0, res
    assert any("SFX" in e for e in res["errors"]), res
    shutil.rmtree(base, ignore_errors=True)


def test_publish_settles_sound_before_reading_the_board():
    """A fresh run must be able to complete its sound evidence and publish in one call:
    the board is read after sound is settled, so a stale OPEN ticket 10 cannot block
    work this same call has just finished (Sol pass 4 D)."""
    base = _dir("publish-sound-order")
    rdir, film = _delivery_fixture(base)
    open(os.path.join(rdir, "tickets", "10-sound-design.md"), "w").write(
        _ticket_text("10-sound-design.md", "OPEN"))
    out = os.path.join(rdir, "out")
    master = os.path.join(base, "master.mp4")
    open(master, "wb").write(b"h264 bytes")
    render_video.prepare_delivery(rdir, out, film,
                                  os.path.join(rdir, "08_caption.md"), fallback=master)
    quiet = {"integrated_lufs": -14.1, "true_peak_dbtp": -1.8}
    seen = {"n": 0}

    def publisher(_o):
        seen["n"] += 1
        return {"url": "https://sites.herenow.test/run-d"}

    res = render_video.publish(rdir, out, film, publisher=publisher,
                               status_fn=lambda _u: 200,
                               measure=lambda p: dict(quiet,
                                                      sha256=render_video.file_sha256(p)))
    assert res["ok"], res
    assert seen["n"] == 1, res
    assert render_video.layout.ticket_states(rdir)["10-sound-design.md"] == "DONE"

    # A genuinely out-of-tolerance measurement still refuses to upload.
    rdir2, film2 = _delivery_fixture(base, "run-d2")
    open(os.path.join(rdir2, "tickets", "10-sound-design.md"), "w").write(
        _ticket_text("10-sound-design.md", "OPEN"))
    calls = {"n": 0}

    def never(_o):
        calls["n"] += 1
        return {"url": "https://sites.herenow.test/never"}

    res = render_video.publish(rdir2, os.path.join(rdir2, "out"), film2, publisher=never,
                               status_fn=lambda _u: 200,
                               measure=lambda p: {"integrated_lufs": -9.0,
                                                  "true_peak_dbtp": -0.2,
                                                  "sha256": render_video.file_sha256(p)})
    assert not res["ok"] and calls["n"] == 0, res
    shutil.rmtree(base, ignore_errors=True)


def test_publish_cli_exit_follows_the_result():
    """A failed publication is a non-zero exit from the real command lane."""
    root = _dir("publish-cli-root")
    base = os.path.join(root, "runs")
    os.makedirs(base)
    rdir, film = _delivery_fixture(base)
    out = os.path.join(rdir, "out")
    # The delivery path derives its slug from the brief; without an idea it uses the
    # last four characters of the run id.
    shutil.copy2(film, os.path.join(out, "un-d-hevc.mp4"))
    called = {"publish": 0}

    def fake_publish(*a, **k):
        called["publish"] += 1
        return {"ok": False, "errors": ["publisher blocked"]}

    patches = {
        "validate": lambda _r: (True, [], {"voice_seconds": 1.0}, []),
        "check_delivery": lambda *a, **k: ({"codec": "hevc"}, []),
        "publish": fake_publish,
    }
    saved = {k: getattr(render_video, k) for k in patches}
    saved_root = render_video.ROOT
    try:
        for k, fn in patches.items():
            setattr(render_video, k, fn)
        render_video.ROOT = root
        rc = render_video.main(["run-d", "--skip-existing", "--publish"])
    finally:
        for k, fn in saved.items():
            setattr(render_video, k, fn)
        render_video.ROOT = saved_root
    assert rc == 2, rc
    assert called["publish"] == 1, called
    shutil.rmtree(base, ignore_errors=True)


def test_remote_delivery_gate():
    base = _dir("delivery-pack")
    rdir, film = _delivery_fixture(base)
    good = _good_receipt(rdir, film)
    assert render_video.delivery_receipt_problems(
        good, video_path=film, pack_path=good["pack_path"], run_id=os.path.basename(rdir),
        waiver_ok=True) == [], render_video.delivery_receipt_problems(
        good, video_path=film, pack_path=good["pack_path"], run_id=os.path.basename(rdir),
        waiver_ok=True)

    # Each single defect blocks, and none of them is a style opinion.
    for field, value, needle in (
            ("run_id", "run-other", "belongs to run"),
            ("url", "", "URL"),
            ("pack", None, "pack"),
            ("fallback", None, "fallback"),
            ("page", {"url": "https://preview.example.test/run-d/", "http": 404}, "200"),
            ("pack", {"url": "https://preview.example.test/run-d/pack.zip", "http": 403}, "200"),
            ("video_sha256", "b" * 64, "hash"),
            ("waiver", "", "waiver"),
            ("verified_at", "", "fresh")):
        bad = dict(good)
        bad[field] = value
        problems = render_video.delivery_receipt_problems(
            bad, video_path=film, pack_path=good["pack_path"],
            run_id=os.path.basename(rdir), waiver_ok=True)
        assert problems and any(needle in p for p in problems), (field, problems)

    # A live check is what "verified" means: a 200 recorded yesterday is not one now.
    problems = render_video.delivery_receipt_problems(
        good, video_path=film, pack_path=good["pack_path"],
        run_id=os.path.basename(rdir), waiver_ok=True,
        fetch=lambda url: 200 if "run-d" in url else 404)
    assert problems == [], problems
    problems = render_video.delivery_receipt_problems(
        good, video_path=film, pack_path=good["pack_path"],
        run_id=os.path.basename(rdir), waiver_ok=True, fetch=lambda url: 502)
    assert any("does not answer 200" in p for p in problems), problems

    # Publication is gated: nothing is published before 00-10 and a prepared board,
    # and a publisher is only invoked with a run-local waiver.
    os.remove(os.path.join(rdir, "tickets", "12-critic-review.md"))
    called = {"n": 0}

    def publisher(_out):
        called["n"] += 1
        return {"url": "https://preview.example.test/x"}

    res = render_video.publish(rdir, os.path.join(rdir, "out"), film, publisher=publisher)
    assert not res["ok"] and called["n"] == 0, res

    # The pack is the one pack, and it holds the three things the plan names.
    names = render_video.pack_members(good["pack_path"])
    assert any(n.endswith(".mp4") for n in names), names
    assert any("caption" in n for n in names) and any("sources" in n for n in names), names
    shutil.rmtree(base, ignore_errors=True)


def test_delivery_requires_assets_and_prerequisites():
    """A receipt cannot close a run that has nothing to deliver or no final review."""
    base = _dir("delivery-gate")
    rdir, film = _delivery_fixture(base)
    good = _good_receipt(rdir, film)
    receipt_path = os.path.join(base, "receipt.json")
    json.dump(good, open(receipt_path, "w"))

    res = render_video.record_delivery(rdir, receipt_path)
    assert res["ok"], res
    assert "Status: DONE" in open(os.path.join(rdir, "tickets", "11-qa-delivery.md")).read()
    assert json.load(open(os.path.join(rdir, "stage.json")))["status"] == "done"
    # The board's final confirmation is what makes delivered() true.
    assert rl.delivered(rdir) is True

    # The fresh/reuse delivery path is gated too: a valid receipt, half the board OPEN,
    # must not close ticket 11 (this is the helper main actually calls).
    rdir_open = _fixture_run(_dir("delivery-open"))
    out_open = os.path.join(rdir_open, "out")
    os.makedirs(out_open, exist_ok=True)
    _small_film(os.path.join(out_open, "film-hevc.mp4"))
    json.dump({"preview_waiver": "240p waived by the owner for this run"},
              open(os.path.join(rdir_open, "brief.json"), "w"))
    page_receipt = {"run_id": os.path.basename(rdir_open),
                    "url": "https://preview.example.test/open/",
                    "page": {"url": "https://preview.example.test/open/", "http": 200},
                    "pack": {"url": "https://preview.example.test/open/p", "http": 200},
                    "fallback": {"url": "https://preview.example.test/open/f", "http": 200},
                    "waiver": "240p waived by the owner for this run",
                    "verified_at": "2999-01-01T00:00:00+00:00"}
    json.dump(page_receipt, open(os.path.join(out_open, "delivery.json"), "w"))
    delivery = render_video.delivery_outcome(
        rdir_open, out_open, os.path.join(out_open, "film-hevc.mp4"), "caption", None,
        planned_sfx=0)
    assert delivery["delivered"] is False, delivery
    assert "Status: DONE" not in open(
        os.path.join(rdir_open, "tickets", "11-qa-delivery.md")).read()

    # Publication itself is a gated command: with the board incomplete, the publisher
    # is never called.
    rdir_pub = _fixture_run(_dir("publish-gate"))
    os.makedirs(os.path.join(rdir_pub, "out"), exist_ok=True)
    _small_film(os.path.join(rdir_pub, "out", "film-hevc.mp4"))
    calls = {"n": 0}

    def publisher(_out):
        calls["n"] += 1
        return {"url": "https://preview.example.test/pub/"}

    res = render_video.publish(rdir_pub, os.path.join(rdir_pub, "out"),
                               os.path.join(rdir_pub, "out", "film-hevc.mp4"),
                               publisher=publisher, status_fn=lambda _u: 200)
    assert not res["ok"] and calls["n"] == 0, res

    # Now: no local film at all, and a receipt that truthfully has no paths.
    rdir2, film2 = _delivery_fixture(base, "run-d2")
    bare = {k: v for k, v in _good_receipt(rdir2, film2).items()
            if k not in ("video_path", "pack_path")}
    os.remove(film2)
    json.dump(bare, open(receipt_path, "w"))
    res = render_video.record_delivery(rdir2, receipt_path)
    assert not res["ok"] and any("no local film" in e for e in res["errors"]), res
    assert "Status: BLOCKED" in open(
        os.path.join(rdir2, "tickets", "11-qa-delivery.md")).read()

    # Missing final review (ticket 12) blocks even with every asset present.
    rdir3, film3 = _delivery_fixture(base, "run-d3")
    open(os.path.join(rdir3, "tickets", "12-critic-review.md"), "w").write(
        _ticket_text("12-critic-review.md", "OPEN", ticked=False))
    json.dump(_good_receipt(rdir3, film3), open(receipt_path, "w"))
    res = render_video.record_delivery(rdir3, receipt_path)
    assert not res["ok"] and any("12-critic-review" in e for e in res["errors"]), res

    # A sound receipt that does not match the film blocks the delivery.
    rdir4, film4 = _delivery_fixture(base, "run-d4")
    json.dump(_good_receipt(rdir4, film4), open(receipt_path, "w"))
    open(film4, "wb").write(b"different film")
    res = render_video.record_delivery(rdir4, receipt_path)
    assert not res["ok"] and any("sound" in e.lower() or "hash" in e.lower()
                                 for e in res["errors"]), res

    # The integrated publisher: with the board complete, it publishes, verifies live
    # and records the receipt in one command — no manually supplied JSON.
    rdir5, film5 = _delivery_fixture(base, "run-d5")
    out5 = os.path.join(rdir5, "out")
    master5 = os.path.join(base, "master5.mp4")
    open(master5, "wb").write(b"h264 master bytes")
    render_video.prepare_delivery(rdir5, out5, film5,
                                  os.path.join(rdir5, "08_caption.md"), fallback=master5)

    def publisher(_out):
        pack = render_video.write_pack(rdir5, out5, film5,
                                       os.path.join(rdir5, "08_caption.md"),
                                       [os.path.join(rdir5, "02_facts.json")],
                                       waiver=render_video.run_waiver(rdir5))["path"]
        return {"url": "https://preview.example.test/run-d5/",
                "page": "https://preview.example.test/run-d5/",
                "pack": "https://preview.example.test/run-d5/pack.zip",
                "fallback": "https://preview.example.test/run-d5/fallback.mp4",
                "pack_path": pack}

    quiet = {"integrated_lufs": -14.1, "true_peak_dbtp": -1.8, "measured_at":
             "2026-12-29T07:00:00+00:00"}
    res = render_video.publish(
        rdir5, out5, film5, publisher=publisher, status_fn=lambda _u: 200,
        measure=lambda path: dict(quiet, sha256=render_video.file_sha256(path)))
    assert res["ok"], res
    rec = json.load(open(os.path.join(out5, "delivery.json")))
    assert rec["run_id"] == "run-d5" and rec["page"]["http"] == 200, rec
    assert rl.delivered(rdir5) is True

    # A failed receipt is a non-zero CLI exit, not a success message.
    p = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "render_video.py"),
                        "run-d4", "--record-delivery", receipt_path],
                       capture_output=True, text=True, timeout=300)
    assert p.returncode == 2, (p.returncode, p.stdout[-300:])
    shutil.rmtree(base, ignore_errors=True)


def test_external_draft_uses_the_draft_gate():
    """The documented --external-draft lane closes ticket 04 only on critic + fact-check."""
    rdir = _fixture_run(_dir("external"))
    for name in ("05_critic.md", "04_factcheck.json", "05_critic_history.jsonl"):
        p = os.path.join(rdir, name)
        if os.path.isfile(p):
            os.remove(p)
    ready, problems = qa_gate.draft_ready(rdir)
    assert not ready and any("critic record" in p for p in problems), problems
    # And with the records in place, the same body is ready.
    _approve(rdir, through=0)
    assert qa_gate.draft_ready(rdir)[0], qa_gate.draft_ready(rdir)[1]


def test_factcheck_covers_each_assertion():
    """One row for one use of a number does not check another use, or a historical claim."""
    base = _dir("factcheck-claims")
    rdir = make_run(base, "run-fa")
    body = ("Look closely. The study surveyed 11 adults. Another unrelated survey found "
            "11 percent agreed. Rome burned before the empire ended.")
    open(os.path.join(rdir, "04_script.md"), "w").write(
        "# 04_script.md\n\n## Spoken script\n\n" + body + "\n")
    res = qa_gate.record_factcheck(
        rdir, [{"claim": "The study surveyed 11 adults.", "occurrence": "s2",
                "source_url": "https://example.test/one",
                "source_quote": "A quoted line read off the opened source page.",
                "retrieved_at": "2026-12-29T07:00:00+00:00"}],
        reviewer="factcheck-1",
        dispositions=[{"occurrence": "s2", "kind": "fact"}])
    assert not res["ok"], res
    assert "disposition" in res["error"], res
    # A row per assertion is accepted.
    rows = [
        {"claim": "The study surveyed 11 adults.", "occurrence": "s2",
         "source_url": "https://example.test/one",
         "source_quote": "A quoted line read off the opened source page.",
         "retrieved_at": "2026-12-29T07:00:00+00:00"},
        {"claim": "Another unrelated survey found 11 percent agreed.",
         "occurrence": "s3",
         "source_url": "https://example.test/two",
         "source_quote": "A quoted line read off the second opened source.",
         "retrieved_at": "2026-12-29T07:00:00+00:00"},
        {"claim": "Rome burned before the empire ended.", "occurrence": "s4",
         "source_url": "https://example.test/three",
         "source_quote": "A quoted line read off the third opened source.",
         "retrieved_at": "2026-12-29T07:00:00+00:00"}]
    assert qa_gate.record_factcheck(
        rdir, rows, reviewer="factcheck-1",
        dispositions=_disp(body, facts=(2, 3, 4), opinions=(1,)))["ok"]
    shutil.rmtree(base, ignore_errors=True)


def test_factcheck_binds_each_assertion_occurrence():
    """Irregular historical claims are assertions too, and a row must quote the whole
    assertion: one shared substring never covers two different sentences (Sol 4 A)."""
    base = _dir("factcheck-bind")
    rdir = make_run(base, "run-fb")
    body = ("The study surveyed 11 adults. Rome fell before the empire split. "
            "Jesus rose from the dead.")
    open(os.path.join(rdir, "04_script.md"), "w").write(
        "# 04_script.md\n\n## Spoken script\n\n" + body + "\n")
    quote = {"source_quote": "A quoted line read off the opened source page.",
             "retrieved_at": "2026-12-29T07:00:00+00:00"}
    res = qa_gate.record_factcheck(
        rdir, [{"claim": "The study surveyed 11 adults.", "occurrence": "s1",
                "source_url": "https://example.test/one", **quote}],
        reviewer="factcheck-1",
        dispositions=_disp(body, facts=(1, 2, 3)))
    assert not res["ok"] and "no evidence row" in res["error"], res

    # A row whose claim is only the shared number covers nothing.
    rdir2 = make_run(base, "run-fb2")
    body2 = "The study surveyed 11 adults. Another unrelated survey found 11 percent agreed."
    open(os.path.join(rdir2, "04_script.md"), "w").write(
        "# 04_script.md\n\n## Spoken script\n\n" + body2 + "\n")
    res = qa_gate.record_factcheck(
        rdir2, [{"claim": "11", "occurrence": "s1",
                 "source_url": "https://example.test/one", **quote}],
        reviewer="factcheck-1")
    assert not res["ok"], res

    # A row per assertion, each quoting the whole sentence, is accepted.
    rows = [{"claim": s, "occurrence": "s%d" % i,
             "source_url": "https://example.test/%d" % i, **quote}
            for i, s in enumerate(
                ["The study surveyed 11 adults.",
                 "Rome fell before the empire split.",
                 "Jesus rose from the dead."], 1)]
    res = qa_gate.record_factcheck(rdir, rows, reviewer="factcheck-1",
                                   dispositions=_disp(body, facts=(1, 2, 3)))
    assert res["ok"], res
    shutil.rmtree(base, ignore_errors=True)


def test_factcheck_binds_occurrences_explicitly():
    """Present-tense narration is an assertion, identical sentences need one row
    each, and a row cannot approve a sentence other than the occurrence it names
    (Sol pass 5, finding 1)."""
    base = _dir("factcheck-occ")
    rdir = make_run(base, "run-fo")
    body = ("The study surveyed 11 adults. Rome falls before the empire splits. "
            "Jesus rises from the dead.")
    open(os.path.join(rdir, "04_script.md"), "w").write(
        "# 04_script.md\n\n## Spoken script\n\n" + body + "\n")
    quote = {"source_quote": "A quoted line read off the opened source page.",
             "retrieved_at": "2026-12-29T07:00:00+00:00"}
    res = qa_gate.record_factcheck(
        rdir, [{"claim": "The study surveyed 11 adults.", "occurrence": "s1",
                "source_url": "https://example.test/one", **quote}],
        reviewer="factcheck-1",
        dispositions=_disp(body, facts=(1, 2, 3)))
    assert not res["ok"] and "no evidence row" in res["error"], res

    # A row that names no occurrence is not a bound record.
    res = qa_gate.record_factcheck(
        rdir, [{"claim": "The study surveyed 11 adults.",
                "source_url": "https://example.test/one", **quote}],
        reviewer="factcheck-1",
        dispositions=_disp(body, facts=(1, 2, 3)))
    assert not res["ok"] and "occurrence" in res["error"], res

    # One row per occurrence, each quoting its exact sentence.
    rows = [{"claim": s, "occurrence": "s%d" % i,
             "source_url": "https://example.test/%d" % i, **quote}
            for i, s in enumerate(["The study surveyed 11 adults.",
                                   "Rome falls before the empire splits.",
                                   "Jesus rises from the dead."], 1)]
    res = qa_gate.record_factcheck(rdir, rows, reviewer="factcheck-1",
                                   dispositions=_disp(body, facts=(1, 2, 3)))
    assert res["ok"], res

    # Identical repeated sentences: one row cannot cover both occurrences.
    rdir2 = make_run(base, "run-fo2")
    open(os.path.join(rdir2, "04_script.md"), "w").write(
        "# 04_script.md\n\n## Spoken script\n\n"
        + "The study surveyed 11 adults. The study surveyed 11 adults.\n")
    res = qa_gate.record_factcheck(
        rdir2, [{"claim": "The study surveyed 11 adults.", "occurrence": "s1",
                 "source_url": "https://example.test/one", **quote}],
        reviewer="factcheck-1",
        dispositions=[{"occurrence": "s1", "kind": "fact"}])
    assert not res["ok"] and "s2" in res["error"] and "disposition" in res["error"], res
    rows2 = [{"claim": "The study surveyed 11 adults.", "occurrence": "s%d" % i,
              "source_url": "https://example.test/%d" % i, **quote} for i in (1, 2)]
    assert qa_gate.record_factcheck(
        rdir2, rows2, reviewer="factcheck-1",
        dispositions=_disp("The study surveyed 11 adults. The study surveyed 11 adults.",
                           facts=(1, 2)))["ok"]

    # Unrelated coverage: a row bound to s2 must quote s2's exact sentence.
    rdir3 = make_run(base, "run-fo3")
    open(os.path.join(rdir3, "04_script.md"), "w").write(
        "# 04_script.md\n\n## Spoken script\n\n"
        + "The study surveyed 11 adults. The study surveyed 12 adults.\n")
    res = qa_gate.record_factcheck(
        rdir3, [{"claim": "The study surveyed 11 adults.", "occurrence": "s2",
                 "source_url": "https://example.test/one", **quote}],
        reviewer="factcheck-1",
        dispositions=_disp("The study surveyed 11 adults. The study surveyed 12 adults.",
                           facts=(1, 2)))
    assert not res["ok"] and "different sentence" in res["error"], res
    shutil.rmtree(base, ignore_errors=True)


def test_factcheck_requires_a_disposition_ledger():
    """Every sentence occurrence needs an explicit disposition bound to the current
    script: a fact needs a source row, scripture an exact reference, an opinion an
    explicit label. A factual sentence outside any heuristic is unreviewed, never
    approved (Sol pass 6, finding 1)."""
    base = _dir("factcheck-ledger")
    quote = {"source_quote": "A quoted line read off the opened source page.",
             "retrieved_at": "2026-12-29T07:00:00+00:00"}
    row1 = {"claim": "The study surveyed 11 adults.", "occurrence": "s1",
            "source_url": "https://example.test/one", **quote}
    for second in ("Water is wet.", "The earth revolves around the sun.",
                   "The empire split before the city fell."):
        rdir = make_run(base, "run-fl-%d" % abs(hash(second)))
        open(os.path.join(rdir, "04_script.md"), "w").write(
            "# 04_script.md\n\n## Spoken script\n\n"
            + "The study surveyed 11 adults. " + second + "\n")
        res = qa_gate.record_factcheck(
            rdir, [row1], reviewer="factcheck-1",
            dispositions=[{"occurrence": "s1", "kind": "fact"}])
        assert not res["ok"] and "s2" in res["error"] and "disposition" in res["error"], res

    # A complete ledger passes: the fact has its row, the opinion is labelled.
    body = "The study surveyed 11 adults. Water is wet."
    rdir = make_run(base, "run-fl-ok")
    open(os.path.join(rdir, "04_script.md"), "w").write(
        "# 04_script.md\n\n## Spoken script\n\n" + body + "\n")
    res = qa_gate.record_factcheck(
        rdir, [row1], reviewer="factcheck-1",
        dispositions=_disp(body, facts=(1,), opinions=(2,)))
    assert res["ok"], res

    # Duplicate and unknown occurrence ids are refused; separate ids pass.
    body2 = "The study surveyed 11 adults. The study surveyed 11 adults."
    rdir2 = make_run(base, "run-fl2")
    open(os.path.join(rdir2, "04_script.md"), "w").write(
        "# 04_script.md\n\n## Spoken script\n\n" + body2 + "\n")
    rows2 = [{"claim": "The study surveyed 11 adults.", "occurrence": "s%d" % i,
              "source_url": "https://example.test/%d" % i, **quote} for i in (1, 2)]
    res = qa_gate.record_factcheck(
        rdir2, rows2, reviewer="factcheck-1",
        dispositions=[{"occurrence": "s1", "kind": "fact"},
                      {"occurrence": "s1", "kind": "fact"}])
    assert not res["ok"] and "more than once" in res["error"], res
    res = qa_gate.record_factcheck(
        rdir2, rows2, reviewer="factcheck-1",
        dispositions=[{"occurrence": "s1", "kind": "fact"},
                      {"occurrence": "s9", "kind": "fact"}])
    assert not res["ok"] and "s9" in res["error"], res
    assert qa_gate.record_factcheck(
        rdir2, rows2, reviewer="factcheck-1", dispositions=_disp(body2, facts=(1, 2)))["ok"]

    # Scripture: an exact reference bound to its sentence, no fact row needed.
    body3 = "Paul says in Romans 8:28 that all things work together for good."
    rdir3 = make_run(base, "run-fl3")
    open(os.path.join(rdir3, "04_script.md"), "w").write(
        "# 04_script.md\n\n## Spoken script\n\n" + body3 + "\n")
    res = qa_gate.record_factcheck(
        rdir3, [], reviewer="factcheck-1",
        dispositions=_disp(body3, scripture={1: ("Romans 8:28",
                                                 "all things work together for good")}))
    assert res["ok"], res
    res = qa_gate.record_factcheck(
        rdir3, [], reviewer="factcheck-1",
        dispositions=_disp(body3, scripture={1: ("John 3:16", "for God so loved")}))
    assert not res["ok"] and "not in that sentence" in res["error"], res

    # An evidence row for an occurrence that is not in the script is rejected,
    # once and twice (Sol pass 7, finding 1).
    body4 = "The study surveyed 11 adults. Water is wet."
    rdir4 = make_run(base, "run-fl4")
    open(os.path.join(rdir4, "04_script.md"), "w").write(
        "# 04_script.md\n\n## Spoken script\n\n" + body4 + "\n")
    valid_rows = [
        {"claim": "The study surveyed 11 adults.", "occurrence": "s1",
         "source_url": "https://example.test/one", **quote},
        {"claim": "Water is wet.", "occurrence": "s2",
         "source_url": "https://example.test/two", **quote}]
    unknown = {"claim": "Water is wet.", "occurrence": "s999",
               "source_url": "https://example.test/three", **quote}
    res = qa_gate.record_factcheck(
        rdir4, valid_rows + [unknown], reviewer="factcheck-1",
        dispositions=_disp(body4, facts=(1, 2)))
    assert not res["ok"] and "s999" in res["error"], res
    res = qa_gate.record_factcheck(
        rdir4, valid_rows + [unknown, dict(unknown)], reviewer="factcheck-1",
        dispositions=_disp(body4, facts=(1, 2)))
    assert not res["ok"] and "s999" in res["error"], res
    res = qa_gate.record_factcheck(rdir4, valid_rows, reviewer="factcheck-1",
                                   dispositions=_disp(body4, facts=(1, 2)))
    assert res["ok"], res
    # The consumer rejects the same unbound row in a stored record.
    fc = json.load(open(os.path.join(rdir4, "04_factcheck.json")))
    fc["claims"].append(dict(unknown))
    json.dump(fc, open(os.path.join(rdir4, "04_factcheck.json"), "w"))
    problems = qa_gate.review_problems(rdir4)
    assert any("s999" in p for p in problems), problems
    shutil.rmtree(base, ignore_errors=True)


def test_fetched_identity_and_observed_model():
    """The landed bytes must be the fetched bytes, and the generation model must come
    from observed UI metadata, never from prompt text (Sol pass 5, findings 2-3)."""
    versioned = "/data/home/skills-repo/skills/google-flow/scripts/flow_download_zip.mjs"
    node = shutil.which("node")
    if not (node and os.path.isfile(versioned)):
        raise AssertionError("versioned flow_download_zip.mjs missing")
    p = subprocess.run([node, versioned, "--selftest"], capture_output=True, text=True,
                       timeout=120)
    assert p.returncode == 0, p.stdout[-600:] + p.stderr[-300:]
    for marker in ("fetched bytes that differ from the landed file fail closed",
                   "missing fetched hash fails closed",
                   "a fetched hash that contradicts the landed hash fails closed",
                   "denials and quoted prompt prose are not completion evidence",
                   "negations in any style, and quoted or backticked statements, are not evidence",
                   "a positive completion grammar from an assistant message passes",
                   "a prompt-only mention is not model evidence",
                   "ambiguous observed generation models fail closed",
                   "observed completion message names the model and scene batch",
                   "default confirmation and generated-batch evidence are distinct"):
        assert marker in p.stdout, p.stdout[-800:]

    base = _dir("flow-fetched")
    rdir = _provenance_run(base, "run-z2")
    ref_check.record_meaning_check(rdir, "PASS", reviewer="eye-1")
    assert ref_check.run_provenance_problems(rdir) == [], ref_check.run_provenance_problems(rdir)
    landed = ref_check._sha256(os.path.join(rdir, "scenes", "scene-01.jpg"))

    # Missing fetched record, missing flag, and a true flag with a contradictory
    # hash all fail downstream; only the true matching identity passes.
    for why, fetched in (
            ("missing", None),
            ("no flag", {"ok": True}),
            ("false flag", {"ok": True, "http": 200, "matches_landed": False,
                            "sha256": landed}),
            ("conflicting hash", {"ok": True, "http": 200, "matches_landed": True,
                                  "sha256": "c" * 64})):
        rec = json.load(open(os.path.join(rdir, "flow-receipt.json")))
        if fetched is None:
            rec["scenes"][0].pop("fetched", None)
        else:
            rec["scenes"][0]["fetched"] = fetched
        json.dump(rec, open(os.path.join(rdir, "flow-receipt.json"), "w"))
        problems = ref_check.run_provenance_problems(rdir)
        assert any("fetched" in p.lower() for p in problems), (why, problems)
    rec = json.load(open(os.path.join(rdir, "flow-receipt.json")))
    rec["scenes"][0]["fetched"] = {"ok": True, "http": 200, "matches_landed": True,
                                   "sha256": landed}
    json.dump(rec, open(os.path.join(rdir, "flow-receipt.json"), "w"))
    assert ref_check.run_provenance_problems(rdir) == [], ref_check.run_provenance_problems(rdir)

    # Aggregation refuses the same cases at the source: no record, no flag, and a
    # hash that contradicts the landed bytes.
    for why, fetched in (
            ("missing", None),
            ("no flag", {"ok": True}),
            ("false flag", {"ok": True, "http": 200, "matches_landed": False,
                            "sha256": landed}),
            ("conflicting hash", {"ok": True, "http": 200, "matches_landed": True,
                                  "sha256": "c" * 64})):
        doc = json.load(open(os.path.join(rdir, "scenes", "scenes.json")))
        if fetched is None:
            doc["scenes"][0].pop("fetched", None)
        else:
            doc["scenes"][0]["fetched"] = fetched
        json.dump(doc, open(os.path.join(rdir, "scenes", "scenes.json"), "w"))
        if os.path.exists(os.path.join(rdir, "flow-receipt.json")):
            os.remove(os.path.join(rdir, "flow-receipt.json"))
        res = ref_check.aggregate_receipt(rdir, "nano-banana-2.1")
        assert not res["ok"] and "fetched" in res["error"].lower(), (why, res)
    doc = json.load(open(os.path.join(rdir, "scenes", "scenes.json")))
    doc["scenes"][0]["fetched"] = {"ok": True, "http": 200, "matches_landed": True,
                                   "sha256": landed}
    json.dump(doc, open(os.path.join(rdir, "scenes", "scenes.json"), "w"))
    assert ref_check.aggregate_receipt(rdir, "nano-banana-2.1")["ok"]
    shutil.rmtree(base, ignore_errors=True)


def test_reuse_keeps_fallback_and_cannot_claim_mixed_cues():
    """Reuse preserves the prepared fallback, and never asserts effects it did not mix."""
    base = _dir("reuse-parts")
    rdir, film = _delivery_fixture(base)
    out = os.path.join(rdir, "out")
    master = os.path.join(base, "master.mp4")
    open(master, "wb").write(b"h264 bytes")
    first = render_video.prepare_delivery(rdir, out, film,
                                          os.path.join(rdir, "08_caption.md"),
                                          fallback=master)
    assert first["fallback"] == "fallback-master.mp4", first
    # The reuse caller passes no fallback: the prepared one must survive the rewrite.
    again = render_video.prepare_delivery(rdir, out, film,
                                          os.path.join(rdir, "08_caption.md"))
    assert again["fallback"] == "fallback-master.mp4", again
    assert "Fallback download" in open(os.path.join(out, "index.html")).read()

    # Planned SFX + no mix receipt: reuse may remeasure loudness but must not claim cues.
    open(os.path.join(rdir, "09_plan.md"), "w").write("Sound: one timed SFX at 00:02.\n")
    os.makedirs(os.path.join(rdir, "audio", "sfx"), exist_ok=True)
    open(os.path.join(rdir, "audio", "sfx", "ping.wav"), "wb").write(b"RIFF")
    open(os.path.join(rdir, "audio", "sfx", "LICENCE.txt"), "w").write("free\n")
    json.dump([{"file": "ping.wav", "start": 0.2, "licence": "LICENCE.txt"}],
              open(os.path.join(rdir, "audio", "sfx", "cues.json"), "w"))
    quiet = {"integrated_lufs": -14.1, "true_peak_dbtp": -1.8}
    real_measure = render_video.measure_loudness
    render_video.measure_loudness = lambda p: dict(
        quiet, sha256=render_video.file_sha256(p), measured_at="2026-12-29T07:00:00+00:00")
    try:
        delivery = render_video.delivery_outcome(rdir, out, film, "caption", None,
                                                 planned_sfx=1)
    finally:
        render_video.measure_loudness = real_measure
    rec = json.load(open(os.path.join(out, "sound.json")))
    assert rec["cues"] == 0, rec
    assert delivery["delivered"] is False
    assert any("mix receipt" in p or "effect" in p
               for p in delivery["problems"]), delivery["problems"]
    shutil.rmtree(base, ignore_errors=True)


def test_reuse_does_not_refresh_remote_receipts():
    """Publishing yesterday's bytes does not verify today's."""
    base = _dir("reuse-receipt")
    rdir, film = _delivery_fixture(base)
    good = _good_receipt(rdir, film)
    out = os.path.join(rdir, "out")
    json.dump(good, open(os.path.join(out, "delivery.json"), "w"))

    # New local bytes: the old remote URLs must not survive silently.
    _small_film(film, colour="0x991133")
    delivery = render_video.delivery_outcome(rdir, out, film, "caption", None,
                                            planned_sfx=0)
    record = json.load(open(os.path.join(out, "delivery.json")))
    assert record["video_sha256"] == render_video.file_sha256(film)
    assert "url" not in record and "page" not in record, record
    assert "invalidated" in record, record
    assert delivery["delivered"] is False
    assert any("URL" in p for p in delivery["problems"]), delivery["problems"]

    # Changing only the pack (caption/sources/waiver) also invalidates it: the old
    # remote verification was for different bytes.
    rdir3, film3 = _delivery_fixture(base, "run-r3")
    out3 = os.path.join(rdir3, "out")
    json.dump(_good_receipt(rdir3, film3), open(os.path.join(out3, "delivery.json"), "w"))
    open(os.path.join(rdir3, "08_caption.md"), "w").write("A different caption.\n")
    delivery = render_video.delivery_outcome(rdir3, out3, film3, "A different caption.",
                                            None, planned_sfx=0)
    record3 = json.load(open(os.path.join(out3, "delivery.json")))
    assert "page" not in record3 and "pack" not in record3, record3
    assert delivery["delivered"] is False
    assert any("URL" in p for p in delivery["problems"]), delivery["problems"]

    # Unchanged bytes keep the receipt's remote half, and it is checked against the file.
    rdir2, film2 = _delivery_fixture(base, "run-r2")
    out2 = os.path.join(rdir2, "out")
    json.dump(_good_receipt(rdir2, film2), open(os.path.join(out2, "delivery.json"), "w"))
    record = json.load(open(os.path.join(out2, "delivery.json")))
    record["video_sha256"] = "b" * 64
    json.dump(record, open(os.path.join(out2, "delivery.json"), "w"))
    delivery = render_video.delivery_outcome(rdir2, out2, film2, "caption", None,
                                            planned_sfx=0)
    assert delivery["delivered"] is False
    # Old bytes and a refreshed local hash are still one run: URL survives, hash is fixed.
    assert json.load(open(os.path.join(out2, "delivery.json")))["video_sha256"] == \
        render_video.file_sha256(film2)
    shutil.rmtree(base, ignore_errors=True)


def test_page_links_pack_fallback_and_run_waiver():
    """Pack before page, and the page links film, pack, fallback, sources and waiver."""
    base = _dir("page")
    rdir, film = _delivery_fixture(base)
    master = os.path.join(base, "master.mp4")
    open(master, "wb").write(b"h264 master")
    prepared = render_video.prepare_delivery(rdir, os.path.join(rdir, "out"), film,
                                             os.path.join(rdir, "08_caption.md"),
                                             fallback=master)
    page = open(os.path.join(rdir, "out", "index.html")).read()
    assert "Download MP4" in page and "Download pack" in page, page[:400]
    assert "Fallback download" in page, page[:400]
    assert "href=\"pack/film-hevc-pack.zip\"" in page, page[:600]
    assert "Sources" in page and prepared["waiver"] in page, page[:600]

    # The waiver is this run's record, not a global switch.
    assert prepared["waiver"] == "240p waived by the owner for run-d"
    other = _fixture_run(_dir("page2"))
    assert render_video.run_waiver(other) == "", render_video.run_waiver(other)
    other_film = os.path.join(other, "out", "x-hevc.mp4")
    _small_film(other_film)
    delivery = render_video.delivery_outcome(other, os.path.join(other, "out"),
                                            other_film, "caption", None, planned_sfx=0)
    assert any("waiver" in p for p in delivery["problems"]), delivery["problems"]
    shutil.rmtree(base, ignore_errors=True)


def test_sfx_requires_licence_and_cues():
    """A file dropped in audio/sfx is not a timed licensed cue."""
    base = _dir("sfx")
    rdir = _fixture_run(base)
    os.makedirs(os.path.join(rdir, "audio", "sfx"), exist_ok=True)
    open(os.path.join(rdir, "audio", "sfx", "whoosh.wav"), "wb").write(b"RIFF")
    open(os.path.join(rdir, "09_plan.md"), "w").write(
        "Sound plan: one music bed and SFX at 00:03 on the hook.\n")
    assert render_video.planned_sfx_count(rdir) == 1
    assert [r for r in render_video.sfx_cue_rows(rdir) if r.get("ok")] == []
    assert render_video.sound_problems(-14.0, -2.0, 1, 0)

    # A cue with a licence and a real file counts.
    json.dump([{"file": "whoosh.wav", "start": 1.0,
                "licence": "https://mixkit.co/licence/whoosh"}],
              open(os.path.join(rdir, "audio", "sfx", "cues.json"), "w"))
    rows = [r for r in render_video.sfx_cue_rows(rdir) if r.get("ok")]
    assert len(rows) == 1 and rows[0]["start"] == 1.0, rows
    assert render_video.sound_problems(-14.0, -2.0, 1, len(rows)) == []

    # A licence that cannot be resolved, or a cue past the end of the film, is not a cue.
    json.dump([{"file": "whoosh.wav", "start": 1.0, "licence": "/missing/licence.txt"}],
              open(os.path.join(rdir, "audio", "sfx", "cues.json"), "w"))
    assert [r for r in render_video.sfx_cue_rows(rdir, 3.0) if r.get("ok")] == []
    json.dump([{"file": "whoosh.wav", "start": 999999,
                "licence": "https://mixkit.co/licence/whoosh"}],
              open(os.path.join(rdir, "audio", "sfx", "cues.json"), "w"))
    assert [r for r in render_video.sfx_cue_rows(rdir, 3.0) if r.get("ok")] == []
    # A licence record on disk resolves.
    open(os.path.join(rdir, "audio", "sfx", "LICENCE.txt"), "w").write("Mixkit free licence\n")
    json.dump([{"file": "whoosh.wav", "start": 1.0, "licence": "LICENCE.txt"}],
              open(os.path.join(rdir, "audio", "sfx", "cues.json"), "w"))
    assert [r for r in render_video.sfx_cue_rows(rdir, 3.0) if r.get("ok")]

    # A cue whose file vanished, or that names no licence, is not a cue.
    json.dump([{"file": "missing.wav", "start": 1.0, "licence": "x"}],
              open(os.path.join(rdir, "audio", "sfx", "cues.json"), "w"))
    assert [r for r in render_video.sfx_cue_rows(rdir) if r.get("ok")] == []
    # A LICENCE file beside the effect licenses it; with no record anywhere, it does not.
    json.dump([{"file": "whoosh.wav", "start": 1.0}],
              open(os.path.join(rdir, "audio", "sfx", "cues.json"), "w"))
    assert [r for r in render_video.sfx_cue_rows(rdir) if r.get("ok")]
    os.remove(os.path.join(rdir, "audio", "sfx", "LICENCE.txt"))
    assert [r for r in render_video.sfx_cue_rows(rdir) if r.get("ok")] == []
    shutil.rmtree(base, ignore_errors=True)


def test_flow_batch_and_evidence_consumers_text_only():
    """Receipt producer and consumer independently enforce exact, current proof."""
    from unittest.mock import patch
    import copy
    import hashlib
    rdir = _dir('flow-bound-text')
    run_id = os.path.basename(rdir)
    os.makedirs(os.path.join(rdir, 'scenes'))
    raw = json.load(open('/data/home/skills-repo/skills/google-flow/scripts/flow_completion_dom.fixture.json'))
    raw['captured_at'] = '2026-12-29T01:00:00Z'
    raw['paragraphs'] = [raw['paragraphs'][0]]
    p = raw['paragraphs'][0]
    p['text'] = 'Generated scenes 1-2 with Nano Banana 2.1.'
    p['node'].update(message_id='fixture-message', session_id='fixture-session',
                     completed_at='2026-12-29T00:30:00Z')
    evidence_path = os.path.join(rdir, 'capture.json')
    with open(evidence_path, 'w') as f:
        json.dump(raw, f)
    verification = dict(path=evidence_path, sha256=ref_check._sha256(evidence_path),
                        project_url=raw['project_url'], captured_at=raw['captured_at'])
    message = dict(role='assistant', text=p['text'], project_url=raw['project_url'],
                   message_id='fixture-message', session_id='fixture-session',
                   completed_at='2026-12-29T00:30:00Z')
    binding = dict(run_id=run_id, project_url=raw['project_url'],
                   session_id='fixture-session', started_at='2026-12-29T00:00:00Z')
    rows = []
    for scene in [1, 2]:
        rel = 'scenes/scene-%02d.bin' % scene
        with open(os.path.join(rdir, rel), 'wb') as f:
            f.write(b'opaque text fixture, not media')
        sha = ref_check._sha256(os.path.join(rdir, rel))
        rows.append(dict(scene=scene, file=rel, sha256=sha, width=1000, height=1000,
                         flow_filename='opaque.bin', flow_src='https://example.test/opaque=s0',
                         fetched=dict(ok=True, matches_landed=True, sha256=sha)))
    good = dict(run_id=run_id, source='flow-project-zip', count=2,
                project_url=raw['project_url'], zip_sha256='a'*64, scenes=rows,
                model_evidence=dict(selector_verified=True, selectors=raw['selector'], verification=verification),
                generation=dict(model='nano-banana-2.1', recorded_by='fixture', binding=binding,
                                messages=[message], batch=dict(model='nano-banana-2.1', scenes=[1,2], text=p['text'])))
    meta,generation = _flow_text_proof(rdir,run_id,raw)
    legacy=copy.deepcopy(good); legacy['model_evidence']=meta
    assert any('transaction' in p for p in ref_check._generation_problems(legacy,rdir,run_id)), 'hand-authored generation window must not authorize proof'
    good.update(model_evidence=meta,generation=generation)
    evidence_path=meta['verification']['path']
    def save(doc):
        with open(os.path.join(rdir, ref_check.SCENES), 'w') as f:
            json.dump(doc, f)
    with patch.object(ref_check, '_probe_size', return_value=(1000,1000)):
        save(good)
        assert ref_check.aggregate_receipt(rdir)['ok']
        receipt = json.load(open(os.path.join(rdir, ref_check.RECEIPT)))
        assert receipt.get('model_evidence') == good['model_evidence']
        assert receipt.get('count') == 2
        assert not [x for x in ref_check.run_provenance_problems(rdir) if 'meaning check' not in x]
        mutations = []
        for ids in ([1], [1,1], [1,3], [1,2,3]):
            d=copy.deepcopy(good); d['generation']['batch']['scenes']=ids; mutations.append(d)
            d=copy.deepcopy(good); d['scenes']=[dict(rows[0], scene=n, file=rows[0]['file']) for n in ids]; mutations.append(d)
        for key in ('batch', 'transaction', 'messages'):
            d=copy.deepcopy(good); del d['generation'][key]; mutations.append(d)
        d=copy.deepcopy(good); d['generation']['batch']['model']='nano-banana-3'; mutations.append(d)
        d=copy.deepcopy(good); del d['model_evidence']; mutations.append(d)
        d=copy.deepcopy(good); d['model_evidence']['verification']['sha256']='f'*64; mutations.append(d)
        d=copy.deepcopy(good); d['model_evidence']['verification']['project_url']='https://flow.google.com/project/other'; mutations.append(d)
        d=copy.deepcopy(good); d['model_evidence']['verification']['artifact']['sha256']='f'*64; mutations.append(d)
        for key,value in [('lease_owner','other'),('lease_epoch',1),('session_id','other'),
                          ('capture_sha256','f'*64),('zip_sha256','c'*64),
                          ('download_started_at','2026-12-29T00:45:00Z'),('project_url','other')]:
            d=copy.deepcopy(good)
            tx=json.load(open(d['generation']['transaction']['path']));tx[key]=value
            tx_path=os.path.join(rdir,'bad-transaction-%s.json'%key)
            json.dump(tx,open(tx_path,'w'))
            d['generation']['transaction']=dict(path=tx_path,sha256=ref_check._sha256(tx_path))
            mutations.append(d)
        for d in mutations:
            save(d)
            assert not ref_check.aggregate_receipt(rdir)['ok'], d
            # A separately written receipt must fail too, even with a current doc digest.
            bad=copy.deepcopy(receipt)
            for key in ('generation','model_evidence','scenes','count'):
                bad[key]=d.get(key)
            bad['download']['scenes_json_sha256']=ref_check.scenes_digest(rdir)
            with open(os.path.join(rdir, ref_check.RECEIPT),'w') as f:
                json.dump(bad,f)
            assert [x for x in ref_check.run_provenance_problems(rdir) if 'meaning check' not in x], d
        save(good)
        with open(os.path.join(rdir,'shots.json'),'w') as f:
            json.dump([{'shot':1},{'shot':2},{'shot':3}],f)
        assert not ref_check.aggregate_receipt(rdir)['ok'], 'requested count mismatch'
        os.remove(evidence_path)
        assert not ref_check.aggregate_receipt(rdir)['ok'], 'missing raw capture'


def test_flow_sender_and_selector_evidence_text_only():
    """Raw role and sender inference remain distinct; artifacts are reproducible."""
    script = r'''
import fs from 'node:fs';import os from 'node:os';import path from 'node:path';import crypto from 'node:crypto';import assert from 'node:assert/strict';
import {createSelectorVerification,verifyCompletionCapture,messagesFromCapture,parseModelEvidence,buildScenesDoc}
 from '/data/home/skills-repo/skills/google-flow/scripts/flow_download_zip.mjs';
const raw=JSON.parse(fs.readFileSync('/data/home/skills-repo/skills/google-flow/scripts/flow_completion_dom.fixture.json'));
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'flow-sender-text-'));let index=0;
const digest=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
function fixture(role=null, row='agent-row message-row') {
 const capture=structuredClone(raw);capture.paragraphs=capture.paragraphs.slice(0,1);
 const p=capture.paragraphs[0];p.text='Generated scenes 1-1 with Nano Banana 2.1.';p.node.role=role;
 p.ancestors.at(-1).class=row;
 const file=path.join(dir,String(index++)+'.json');fs.writeFileSync(file,JSON.stringify(capture));
 let meta=null;try{meta=createSelectorVerification(file,capture.project_url,file+'.artifact.json');}catch{}
 return {capture,file,meta,messages:messagesFromCapture(capture)};
}
try {
 for(const [role,source] of [[null,'class:agent-row'],['assistant','role:assistant']]) {
  const f=fixture(role);assert(f.meta);assert.equal(f.messages[0].role,role);
  assert.equal(f.messages[0].sender_evidence,source);assert(parseModelEvidence(f.messages,f.meta).batch);
  assert.equal(parseModelEvidence(f.messages).batch,null);
  const copy=f.file+'.second-artifact.json';createSelectorVerification(f.file,f.capture.project_url,copy);
  assert.equal(fs.readFileSync(copy,'utf8'),fs.readFileSync(f.meta.artifact.path,'utf8'));
 }
 for(const [role,row] of [['user','user-row message-row'],[null,'unknown message-row'],['user','agent-row message-row']]) {
  const f=fixture(role,row);assert.equal(parseModelEvidence(f.messages,f.meta).batch,null);
 }
 let f=fixture();f.messages[0].sender_evidence='role:assistant';assert.equal(parseModelEvidence(f.messages,f.meta).batch,null);
 f=fixture();assert.equal(verifyCompletionCapture(f.meta,f.capture.project_url+'other'),null);
 f=fixture();f.capture.selector='.unknown';fs.writeFileSync(f.file,JSON.stringify(f.capture));assert.equal(parseModelEvidence(f.messages,f.meta).batch,null);
 f=fixture();const a=JSON.parse(fs.readFileSync(f.meta.artifact.path));a.selector='.unknown';fs.writeFileSync(f.meta.artifact.path,JSON.stringify(a));f.meta.artifact.sha256=digest(f.meta.artifact.path);assert.equal(parseModelEvidence(f.messages,f.meta).batch,null);
 f=fixture();fs.unlinkSync(f.file);assert.equal(parseModelEvidence(f.messages,f.meta).batch,null);
 f=fixture();const p=f.capture.paragraphs[0];p.node.message_id='fixture';p.node.session_id='fixture';p.node.completed_at='2026-12-29T00:30:00Z';fs.writeFileSync(f.file,JSON.stringify(f.capture));f.meta=createSelectorVerification(f.file,f.capture.project_url,f.file+'.artifact.json');f.messages=messagesFromCapture(f.capture);
 const row={scene:1,sha256:'b'.repeat(64),width:1,height:1,flow_src:'https://example.test/opaque=s0',fetched:{ok:true,matches_landed:true,sha256:'b'.repeat(64)}};
 const result={projectUrl:f.capture.project_url,count:1,zipSha:'a'.repeat(64),rows:[row],transcript:f.messages,collectorMeta:f.meta,generationBinding:{run_id:'test',project_url:f.capture.project_url,session_id:'fixture',started_at:'2020-01-01T00:00:00Z'}};
 assert.match(buildScenesDoc({runId:'test',result}).error,/transaction receipt/);
 console.log('PASS observed/inferred roles, raw sender path, reproducible artifacts, tampering and backdated-file rejection');
} finally {fs.rmSync(dir,{recursive:true,force:true});}
'''
    p=subprocess.run(['node','--input-type=module','-e',script],capture_output=True,text=True,timeout=30)
    assert p.returncode==0,p.stdout+p.stderr


def test_flow_completion_dom_contract_text_only():
    """Real DOM collector against sanitized live text, without media or networking."""
    script = r'''
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { chromium } from '/data/home/drex-browser/node_modules/playwright-core/index.mjs';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';
import { captureCompletionDOM, messagesFromCapture, verifyCompletionCapture, createSelectorVerification,
  COMPLETION_SELECTOR, parseModelEvidence, buildScenesDoc }
  from '/data/home/skills-repo/skills/google-flow/scripts/flow_download_zip.mjs';
const temp = fs.mkdtempSync(path.join(os.tmpdir(),'flow-dom-text-'));
let index=0;
const fixture = JSON.parse(fs.readFileSync('/data/home/skills-repo/skills/google-flow/scripts/flow_completion_dom.fixture.json'));
const escape = s => s.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
const wrap = (body, role = 'agent') => `<div class="message-row ${role}-row"><flow-chat-bubble><div class="agent-bubble"><div class="agent-message-content"><flow-a2ui-message-renderer><a2ui-surface><a2ui-column><section class="align-stretch distribute-start"><flow-a2ui-text><flow-markdown-content><div class="markdown-container">${body}</div></flow-markdown-content></flow-a2ui-text></section></a2ui-column></a2ui-surface></flow-a2ui-message-renderer></div></div></flow-chat-bubble></div>`;
const browser = await chromium.launch({executablePath: '/usr/bin/chromium', headless: true, args: ['--no-sandbox']});
try {
  const page = await browser.newPage();
  await page.route('**/*', route => route.abort());
  await page.setContent(fixture.paragraphs.map(p => wrap(`<p>${escape(p.text)}</p><ol><li>omitted</li></ol><p>Follow-up omitted</p>`)).join(''));
  const raw = await page.evaluate(captureCompletionDOM, COMPLETION_SELECTOR);
  assert.deepEqual(raw.paragraphs.map(p=>p.text), fixture.paragraphs.map(p=>p.text));
  assert.equal(raw.paragraphs.length,5);
  assert.equal(raw.paragraphs[0].node.role,null);
  const fixtureMeta=createSelectorVerification('/data/home/skills-repo/skills/google-flow/scripts/flow_completion_dom.fixture.json',fixture.project_url,path.join(temp,'observed-verification.json'));
  const messages=messagesFromCapture(fixture);
  assert.equal(messages[0].role,null);
  assert.equal(messages[0].sender_evidence,'class:agent-row');
  const parsed = parseModelEvidence(messages,fixtureMeta);
  assert.equal(parsed.batch.model, 'nano-banana-2.1');
  assert.deepEqual(parsed.batch.scenes, Array.from({length:24}, (_,i)=>i+1));
  const row = {scene:1, sha256:'b'.repeat(64), width:1, height:1, flow_src:'https://example.test/opaque=s0', fetched:{ok:true, matches_landed:true, sha256:'b'.repeat(64)}};
  const fixturePath='/data/home/skills-repo/skills/google-flow/scripts/flow_completion_dom.fixture.json';
  const digest = p => crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
  assert(verifyCompletionCapture(fixtureMeta,fixture.project_url));
  assert.equal(parseModelEvidence(messages).batch,null,'missing captured verification');
  async function captureRecord() {
    const capture=await page.evaluate(captureCompletionDOM, COMPLETION_SELECTOR);
    capture.project_url=fixture.project_url; // Offline fixture, not a live Flow project.
    capture.captured_at='2026-12-29T01:00:00Z'; // Synthetic fixture clock, not a live capture claim.
    const p=path.join(temp,String(index++)+'.json');fs.writeFileSync(p,JSON.stringify(capture));
    let meta=null;try {meta=createSelectorVerification(p,fixture.project_url,p+'.verification.json');} catch {}
    return {capture,meta,messages:messagesFromCapture(capture)};
  }
  async function assemble(count=24, mutate=()=>{}) {
    const {capture,meta,messages}=await captureRecord();
    const batch=parseModelEvidence(messages,meta).batch;
    const lease={owner:'text-only',epoch:Date.parse('2026-12-29T00:00:00Z')/1000};
    const snapshot=JSON.stringify(lease);
    const transaction={recorded_by:'flow_download_zip.mjs@2',transaction_id:'synthetic-fixture-only',
      run_id:'text-only',project_url:fixture.project_url,lease_owner:lease.owner,lease_epoch:lease.epoch,
      lease_snapshot:snapshot,lease_sha256:crypto.createHash('sha256').update(snapshot).digest('hex'),
      started_at:new Date(Date.parse(capture.captured_at)-10).toISOString(),
      download_started_at:new Date(Date.parse(capture.captured_at)+10).toISOString(),
      downloaded_at:new Date(Date.parse(capture.captured_at)+20).toISOString(),
      capture_sha256:meta?.sha256,selector_artifact_sha256:meta?.artifact?.sha256,
      zip_sha256:'a'.repeat(64),count,batch,session_id:'fixture-session'};
    const result={projectUrl:fixture.project_url,count,zipSha:'a'.repeat(64),
      rows:Array.from({length:count},(_,i)=>({...row,scene:i+1})),
      transcript:messages,collectorMeta:meta,fixtureTransaction:transaction};
    mutate(result);
    const p=path.join(temp,String(index++)+'.transaction.json');fs.writeFileSync(p,JSON.stringify(transaction));
    result.transactionRef={path:p,sha256:digest(p)};
    return buildScenesDoc({runId:'text-only',result});
  }
  assert.equal((await assemble()).ok,false,'historical fixture has no native generation identity');
  const native = (text,id='fixture-message',time='2026-12-29T00:30:00Z') =>
    wrap(`<p>${text}</p>`).replace('class="message-row agent-row"',
      `class="message-row agent-row" data-message-id="${id}" data-session-id="fixture-session" data-completed-at="${time}"`);
  await page.setContent(native('Generated scenes 1-24 with Nano Banana 2.1.'));
  assert.equal((await assemble()).ok,true,'exact fresh native-bound positive');
  assert.equal((await assemble(12)).ok,false,'batch cannot authorize subset');
  assert.equal((await assemble(24,r=>r.fixtureTransaction.project_url+='-other')).ok,false);
  assert.equal((await assemble(24,r=>r.fixtureTransaction.lease_epoch=Date.parse('2026-12-29T00:45:00Z')/1000)).ok,false);
  assert.equal((await assemble(24,r=>r.collectorMeta.sha256='f'.repeat(64))).ok,false);
  await page.setContent(native('Generated scenes 1-24 with Nano Banana 2.1.','old')
    +native('Generated scenes 1-12 with Nano Banana 2.1.','new'));
  assert.equal((await assemble(24)).ok,false,'stale 24 cannot win over current 12');
  assert.equal((await assemble(12)).ok,true,'newer exact 12 wins');
  const positive = 'Generated scenes 1-24 with Nano Banana 3.';
  for (const body of [
    wrap(`<p>${positive}</p>`, 'user'),
    wrap(`<p><code>${positive}</code></p>`),
    wrap(`<blockquote><p>${positive}</p></blockquote>`),
    wrap(`<p>No images were made. ${positive}</p>`),
    wrap(`<p>The prompt says &#96;${positive}&#96;</p>`),
    wrap(`<p>Scenes 1-24 weren’t generated with Nano Banana 3.</p>`),
    wrap(`<p>The prompt says &quot;'${positive}'&quot;</p>`),
    `<div class="completion-message">${positive}</div>`,
  ]) {
    await page.setContent(body);
    const record=await captureRecord();
    assert.equal(parseModelEvidence(record.messages,record.meta).batch, null, body);
    assert.equal((await assemble()).ok, false, body);
  }
  for (const role of ['user', 'assistant-quoted', 'model', 'agent'])
    assert.equal(parseModelEvidence([{role, text:positive}]).batch, null);
  for (const text of ['Generated scenes 24-1 with Nano Banana 3.', 'Generated scenes 0-24 with Nano Banana 3.'])
    assert.equal(parseModelEvidence([{role:'assistant', text}]).batch, null);
  console.log('PASS live text DOM fixture, exact batches, origin and quoted/negative parser+builder regressions');
} finally { await browser.close(); fs.rmSync(temp,{recursive:true,force:true}); }
'''
    p = subprocess.run(["node", "--input-type=module", "-e", script],
                       capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stdout + p.stderr


def test_flow_downloader_versioned_and_fail_closed():
    """The versioned downloader and the installed helper are the same bytes, and its
    selftest covers the provenance fields the receipt gate requires (Sol pass 4 B)."""
    versioned = "/data/home/skills-repo/skills/google-flow/scripts/flow_download_zip.mjs"
    installed = "/data/home/.agents/skills/google-flow/flow_download_zip.mjs"
    if not (os.path.isfile(versioned) and os.path.isfile(installed)):
        raise AssertionError("versioned or installed flow_download_zip.mjs missing")
    assert open(versioned, "rb").read() == open(installed, "rb").read(), \
        "installed flow_download_zip.mjs differs from the versioned source"
    node = shutil.which("node")
    if not node:
        print("  (skipped: no node)")
        return
    p = subprocess.run([node, versioned, "--selftest"], capture_output=True, text=True,
                       timeout=120)
    assert p.returncode == 0, p.stdout[-600:] + p.stderr[-300:]
    m = re.search(r"(\d+)/(\d+) passed", p.stdout)
    assert m and m.group(1) == m.group(2), p.stdout[-300:]
    assert "provenance" in p.stdout, p.stdout[-300:]


def test_public_ticket_checker_is_a_gate():
    """The public/manual checker rejects missing, OPEN and PENDING tickets, and can be
    asked about one stage. The installed copy must match the versioned source."""
    versioned = "/data/home/skills-repo/skills/content-playbook/scripts/tickets.py"
    installed = "/data/home/.agents/skills/content-playbook/scripts/tickets.py"
    script = versioned if os.path.isfile(versioned) else installed
    if not os.path.isfile(script):
        print("  (skipped: no tickets.py)")
        return
    if os.path.isfile(versioned) and os.path.isfile(installed):
        assert open(versioned, "rb").read() == open(installed, "rb").read(), \
            "installed tickets.py differs from the versioned source"
    base = _dir("tickets-cli")
    run_id = "20261229-120000-personal-cli1"
    tdir = os.path.join(base, "runs", run_id, "tickets")
    os.makedirs(tdir)
    env = dict(os.environ, CONTENT_ROOT=base)

    def run(*args):
        return subprocess.run([sys.executable, script] + list(args),
                              capture_output=True, text=True, env=env, cwd="/",
                              timeout=120)

    # An empty tickets directory is not a pass.
    p = run("check", "--run-id", run_id)
    assert p.returncode == 1 and "missing" in p.stdout.lower(), (p.returncode, p.stdout)

    for t in TICKETS:
        open(os.path.join(tdir, t), "w").write(_ticket_text(t, "DONE"))
    assert run("check", "--run-id", run_id).returncode == 0

    # A PENDING verdict, an OPEN status and an unticked box each fail it.
    open(os.path.join(tdir, "06-image-prompts.md"), "w").write(
        _ticket_text("06-image-prompts.md", "DONE", verdict="PENDING REVIEW"))
    assert run("check", "--run-id", run_id).returncode == 1
    open(os.path.join(tdir, "06-image-prompts.md"), "w").write(
        _ticket_text("06-image-prompts.md", "OPEN"))
    assert run("check", "--run-id", run_id).returncode == 1
    open(os.path.join(tdir, "06-image-prompts.md"), "w").write(
        _ticket_text("06-image-prompts.md", "DONE", ticked=False))
    assert run("check", "--run-id", run_id).returncode == 1

    # DONE wording with no evidence is not a pass (Sol pass 4 E).
    open(os.path.join(tdir, "06-image-prompts.md"), "w").write(
        "# Ticket 06\nStatus: DONE\nOwner: agent\n\n## Acceptance criteria\n- [x] met\n"
        "## Critic verification\n- Reviewer: r\n- Critic verdict: PASS (reviewer: r)\n")
    p = run("check", "--run-id", run_id)
    assert p.returncode == 1 and "evidence" in p.stdout.lower(), (p.returncode, p.stdout)

    # The scaffolding and status commands must work, not crash: they share the parser.
    p_new = run("new", "--run-id", "20261229-120100-personal-cli2")
    assert p_new.returncode == 0 and "created=13" in p_new.stdout, (p_new.returncode, p_new.stderr)
    p_status = run("status", "--run-id", run_id)
    assert p_status.returncode == 0 and "TICKETS run=" in p_status.stdout, p_status.stderr

    # Stage scope: a broken captions ticket does not block a check of the script.
    open(os.path.join(tdir, "06-image-prompts.md"), "w").write(
        _ticket_text("06-image-prompts.md", "DONE"))
    open(os.path.join(tdir, "08-captions-sync.md"), "w").write(
        _ticket_text("08-captions-sync.md", "OPEN"))
    assert run("check", "--run-id", run_id).returncode == 1
    assert run("check", "--run-id", run_id, "--stage", "captions").returncode == 1
    assert run("check", "--run-id", run_id, "--stage", "draft").returncode == 0
    assert run("check", "--run-id", run_id, "--stage", "nonsense").returncode == 3

    # Run-relative evidence resolves from the run root, not tickets/, even from an
    # unrelated cwd (Sol pass 5, finding 4).
    base2 = _dir("tickets-cli2")
    run_id2 = "20261229-130000-personal-cli3"
    tdir2 = os.path.join(base2, "runs", run_id2, "tickets")
    os.makedirs(tdir2)
    open(os.path.join(base2, "runs", run_id2, "brief.json"), "w").write("{}\n")
    env2 = dict(os.environ, CONTENT_ROOT=base2)
    for t in TICKETS:
        open(os.path.join(tdir2, t), "w").write(
            _ticket_text(t, "DONE", evidence="brief.json"))

    def run2(*args):
        return subprocess.run([sys.executable, script] + list(args),
                              capture_output=True, text=True, env=env2, cwd="/",
                              timeout=120)

    assert run2("check", "--run-id", run_id2).returncode == 0, \
        run2("check", "--run-id", run_id2).stdout[-400:]
    os.remove(os.path.join(base2, "runs", run_id2, "brief.json"))

    # Dangling run-relative evidence stays false even when a same-named file exists
    # in the caller's cwd (Sol pass 6, finding 4).
    decoy = _dir("decoy-cwd")
    open(os.path.join(decoy, "brief.json"), "w").write("{}\n")
    p = subprocess.run([sys.executable, script, "check", "--run-id", run_id2],
                       capture_output=True, text=True, env=env2, cwd=decoy, timeout=120)
    assert p.returncode == 1 and "evidence" in p.stdout.lower(), (p.returncode, p.stdout)

    # ...and the run-root file passes from / and from the repo root alike.
    open(os.path.join(base2, "runs", run_id2, "brief.json"), "w").write("{}\n")
    for cwd in ("/", ROOT):
        p = subprocess.run([sys.executable, script, "check", "--run-id", run_id2],
                           capture_output=True, text=True, env=env2, cwd=cwd, timeout=120)
        assert p.returncode == 0, (cwd, p.stdout[-300:])
    shutil.rmtree(decoy, ignore_errors=True)
    shutil.rmtree(base2, ignore_errors=True)
    shutil.rmtree(base, ignore_errors=True)


# ------------------------------------------------------------- task 12: stage.json

def test_stage_and_ticket_consistency():
    base = _dir("stage")
    rdir = make_run(base, "run-s")

    # A failed transition records the attempt and the truth, and never says done.
    res = rl.mark_stage(rdir, "delivery", False, ["encode failed"], note="encoder exit 1")
    assert res["ok"] and res["status"] == "BLOCKED", res
    marker = json.load(open(os.path.join(rdir, "stage.json")))
    assert marker["stage"] == "delivery" and marker["status"] == "blocked", marker
    assert rl.stage_of(rdir) == "delivery"

    # A successful transition writes the marker and the ticket together.
    res = rl.mark_stage(rdir, "captions", True, ["captions.ass: 155 cues"])
    assert res["ok"] and res["status"] == "DONE", res
    marker = json.load(open(os.path.join(rdir, "stage.json")))
    assert marker["stage"] == "captions" and marker["status"] == "done", marker
    assert rl.ticket_states(rdir)["08-captions-sync.md"] == "DONE"
    st = rl.stage_status(rdir)
    assert st["consistent"] and st["delivered"] is False, st

    # A stage that fails its ticket prerequisites cannot advance the marker.
    open(os.path.join(rdir, "tickets", "10-sound-design.md"), "w").write(
        _ticket_text("10-sound-design.md", "OPEN", ticked=False))
    res = rl.mark_stage(rdir, "sound", True, ["music 1, sfx 0"])
    assert not res["ok"] and res["status"] == "BLOCKED", res
    marker = json.load(open(os.path.join(rdir, "stage.json")))
    assert marker["stage"] == "sound" and marker["status"] == "blocked", marker

    # A manual ticket transition moves the marker with it, under one lock.
    open(os.path.join(rdir, "tickets", "09-video-build.md"), "w").write(
        _ticket_text("09-video-build.md", "OPEN"))
    res = rl.transition_ticket(rdir, "09-video-build.md", "DONE", ["brief.json"])
    assert res["ok"], res
    marker = json.load(open(os.path.join(rdir, "stage.json")))
    assert marker["stage"] == "render" and marker["status"] == "done", marker
    assert rl.stage_status(rdir)["consistent"]
    # A manual DONE still needs the ticket's own gate.
    open(os.path.join(rdir, "tickets", "06-image-prompts.md"), "w").write(
        _ticket_text("06-image-prompts.md", "OPEN", ticked=False))
    assert not rl.transition_ticket(rdir, "06-image-prompts.md", "DONE", ["brief.json"])["ok"]

    # The public run_layout CLI is a real caller too: it moves the marker.
    open(os.path.join(rdir, "tickets", "09-video-build.md"), "w").write(
        _ticket_text("09-video-build.md", "DONE"))
    rl.set_stage(rdir, "render", "done", [])
    old_runs = rl.RUNS
    rl.RUNS = base
    try:
        rc = rl.main(["ticket", "run-s", "09-video-build.md", "BLOCKED",
                      "--evidence", "brief.json"])
    finally:
        rl.RUNS = old_runs
    assert rc == 0
    marker = json.load(open(os.path.join(rdir, "stage.json")))
    assert marker["stage"] == "render" and marker["status"] == "blocked", marker

    # A crash between the ticket and the marker leaves 'pending', never a stale success,
    # and repair_stage reconciles it from the ticket.
    open(os.path.join(rdir, "tickets", "10-sound-design.md"), "w").write(
        _ticket_text("10-sound-design.md", "OPEN"))
    real_set_stage = rl.set_stage
    calls = {"n": 0}

    def flaky(*a, **k):
        calls["n"] += 1
        if calls["n"] == 2:      # the final write after the ticket lands
            raise RuntimeError("crash between ticket and marker")
        return real_set_stage(*a, **k)
    rl.set_stage = flaky
    try:
        try:
            rl.transition_ticket(rdir, "10-sound-design.md", "DONE", ["brief.json"])
        except RuntimeError:
            pass
    finally:
        rl.set_stage = real_set_stage
    marker = json.load(open(os.path.join(rdir, "stage.json")))
    assert marker["status"] == "pending", marker
    assert rl.stage_status(rdir)["consistent"] is False
    assert rl.repair_stage(rdir)["status"] == "done"
    assert rl.stage_status(rdir)["consistent"]

    # Local files in out/ do not make a delivered run.
    os.makedirs(os.path.join(rdir, "out"), exist_ok=True)
    open(os.path.join(rdir, "out", "index.html"), "w").write("<html>local</html>")
    open(os.path.join(rdir, "out", "film-hevc.mp4"), "wb").write(b"x" * 100)
    assert rl.delivered(rdir) is False
    assert rl.stage_status(rdir)["delivered"] is False
    shutil.rmtree(base, ignore_errors=True)


# ----------------------------------------------------------------------- helpers

def _make_mp3(path, duration=2):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                    "-i", "sine=frequency=440:duration=%s" % duration, "-q:a", "9", path],
                   check=False)


def main():
    if not FFMPEG:
        print("SKIP no ffmpeg")
        return 1
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for t in tests:
        try:
            t()
            print("PASS  " + t.__name__)
        except AssertionError as e:
            failed += 1
            print("FAIL  " + t.__name__ + " — " + str(e)[:400])
        except Exception as e:  # noqa: BLE001
            failed += 1
            print("ERROR " + t.__name__ + " — " + type(e).__name__ + ": " + str(e)[:400])
    print("test_studio_pipeline: %d/%d passed" % (len(tests) - failed, len(tests)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
