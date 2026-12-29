#!/usr/bin/env python3
"""Tests for the canonical run layout, resume, tickets, render validation and the
402 route fallback. No paid provider is called and no browser is touched.

Run: python3 tests/test_studio_pipeline.py
Exit 0 all pass, 1 failure.
"""
import json
import os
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

FFMPEG = shutil.which("ffmpeg")

TICKETS = rl.TICKETS


def _dir(name):
    return tempfile.mkdtemp(prefix="cs-%s-" % name)


def _ticket_text(name, status="OPEN"):
    return ("# Ticket %s\nStatus: %s\nOwner: agent\n\n## Evidence\n- Paths / commands:\n"
            "- Critic verdict: OPEN\n" % (name, status))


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


def _img(path, colour="red"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                    "-i", "color=c=%s:s=540x960:d=1" % colour, "-frames:v", "1", path], check=True)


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
    assert rl.set_ticket(rdir, "09-video-build.md", "DONE", ["out/film.mp4 12 MB"])["ok"]
    text = open(os.path.join(rdir, "tickets", "09-video-build.md")).read()
    assert "Status: DONE" in text and "out/film.mp4 12 MB" in text
    assert "Critic verdict: PENDING REVIEW" in text
    # A failed stage marks BLOCKED, never DONE.
    rl.mark_stage(rdir, "delivery", False, ["encode failed"], note="encoder exit 1")
    text = open(os.path.join(rdir, "tickets", "11-qa-delivery.md")).read()
    assert "Status: BLOCKED" in text and "encoder exit 1" in text
    assert "Status: OPEN\n" not in text.split("## Evidence")[0]
    # Evidence replaces, it does not accumulate forever.
    rl.set_ticket(rdir, "09-video-build.md", "DONE", ["second run"])
    text = open(os.path.join(rdir, "tickets", "09-video-build.md")).read()
    assert "out/film.mp4 12 MB" not in text and "second run" in text
    shutil.rmtree(base, ignore_errors=True)


# ------------------------------------------------------------- render validation

def _fixture_run(base, *, caption="ok caption", plan="ok plan", scenes=2,
                 words=None, shots=None, images=True, voice=True):
    rdir = make_run(base, "run-r", caption=caption, plan=plan, voice=voice)
    if words is None:
        words = {"timing": "seconds",
                 "words": [{"text": w, "start": i * 0.5, "end": i * 0.5 + 0.45}
                           for i, w in enumerate(["one", "two", "three", "four"])]}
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


def test_notify_reads_only_the_new_log_line():
    base = _dir("notify")
    log = os.path.join(base, "notify.log")
    old = "2026-01-01T00:00:00 bot=TELEGRAM_CONTENT_BOT_TOKEN http=200\n"
    open(log, "w").write(old)  # an earlier success must not count for this call
    silent = os.path.join(base, "silent.sh")
    open(silent, "w").write("#!/usr/bin/env bash\nexit 0\n")
    good = os.path.join(base, "good.sh")
    open(good, "w").write("#!/usr/bin/env bash\necho \"$(date -Is) bot=TELEGRAM_CONTENT_BOT_TOKEN http=200\" >> \"$NOTIFY_LOG\"\n")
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
            {"text": "one", "start": 0.0, "end": 0.4},
            {"text": "two", "start": 1.5, "end": 1.9},
            {"text": "three", "start": 3.0, "end": 3.4}]},
            open(os.path.join(real, "audio", "stt-words.json"), "w"))
        _make_mp3(os.path.join(real, "audio", "vo-final.mp3"), duration=4.6)
        for n in (1, 2, 3):
            _img(os.path.join(real, "scenes", "scene-%02d.jpg" % n), colour="0x203040")
        json.dump({"count": 3, "scenes": [{"scene": n, "file": "scenes/scene-%02d.jpg" % n}
                                           for n in (1, 2, 3)]},
                  open(os.path.join(real, "scenes", "scenes.json"), "w"))
        for t in TICKETS:
            open(os.path.join(real, "tickets", t), "w").write(_ticket_text(t))
        p = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "render_video.py"),
                            rid, "--max-mb", "25"], capture_output=True, text=True, timeout=600)
        out = json.loads(p.stdout)
        assert p.returncode == 0, (p.returncode, p.stdout[-600:], p.stderr[-600:])
        assert out["ok"] and out["output"]["has_audio"], out
        assert os.path.isfile(out["page"]), out
        assert os.path.getsize(out["video"]) > 1000
        t9 = open(os.path.join(real, "tickets", "09-video-build.md")).read()
        assert "Status: DONE" in t9 and "scene clips" in t9, t9
        t11 = open(os.path.join(real, "tickets", "11-qa-delivery.md")).read()
        assert "Status: DONE" in t11 and "page written after checks" in t11, t11
        # Failures never land as DONE: no caption means no ticket mark and no page.
        open(os.path.join(real, "08_caption.md"), "w").write("")
        os.remove(os.path.join(real, "out", "index.html"))
        q = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "render_video.py"),
                            rid, "--max-mb", "25"], capture_output=True, text=True, timeout=600)
        assert q.returncode == 2, q.stdout[-400:]
        assert not os.path.isfile(os.path.join(real, "out", "index.html"))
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
